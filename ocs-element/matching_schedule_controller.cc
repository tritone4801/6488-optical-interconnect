#include <sst/core/component.h>
#include <sst/core/event.h>
#include <sst/core/link.h>
#include <sst/core/output.h>
#include <sst/core/params.h>
#include <sst/core/timeConverter.h>

#include <cinttypes>
#include <cstdint>
#include <cmath>
#include <fstream>
#include <limits>
#include <sstream>
#include <string>
#include <vector>

#include "reconfig_state.h"

namespace {

std::string
trim(const std::string& text)
{
    const auto first = text.find_first_not_of(" \t\r\n");
    if ( first == std::string::npos ) return "";
    const auto last = text.find_last_not_of(" \t\r\n");
    return text.substr(first, last - first + 1);
}

std::vector<std::string>
split(const std::string& text, char delim)
{
    std::vector<std::string> out;
    std::stringstream ss(text);
    std::string tok;
    while ( std::getline(ss, tok, delim) ) out.push_back(trim(tok));
    return out;
}

std::vector<int>
parse_vector_matching(const std::string& text)
{
    std::vector<int> out;
    for ( const auto& tok : split(text, ',') ) {
        if ( !tok.empty() ) out.push_back(std::stoi(tok));
    }
    return out;
}

} // namespace

namespace Reconfig {

class MatchingScheduleEvent : public SST::Event
{
public:
    MatchingScheduleEvent(
        std::vector<int> next,
        bool complete,
        bool has_future = false,
        SST::SimTime_t next_start_ps = 0) :
        assignment(std::move(next)),
        completion(complete),
        has_future_reconfiguration(has_future),
        next_reconfiguration_start_time_ps(next_start_ps)
    {}
    std::vector<int> assignment;
    bool completion = false;
    bool has_future_reconfiguration = false;
    SST::SimTime_t next_reconfiguration_start_time_ps = 0;
};

class MatchingScheduleController : public SST::Component
{
public:
    SST_ELI_REGISTER_COMPONENT(
        MatchingScheduleController,
        "reconfig",
        "matching_schedule_controller",
        SST_ELI_ELEMENT_VERSION(0, 0, 1),
        "CSV-driven controller for reconfig.matching_switch.",
        COMPONENT_CATEGORY_NETWORK
    )

    SST_ELI_DOCUMENT_PARAMS(
        {"state_key", "StateManager key shared with matching_switch."},
        {"schedule_file", "CSV file: time_ns,matching. Matching may be 1,0,3,2 or 0-1;2-3."},
        {"ocs_radix", "Number of active lightpaths/pairs. The total port count is 2 * ocs_radix."},
        {"radix", "Legacy alias for total switch ports. Must equal 2 * ocs_radix when both are set.", "4"},
        {"port_count", "Explicit total switch ports. Must equal 2 * ocs_radix when both are set."},
        {"reconfiguration_latency_ns", "Time between taking the OCS unavailable and installing the new matching.", "0"},
        {"verbose", "Emit matching update logging.", "0"},
    )

    MatchingScheduleController(SST::ComponentId_t cid, SST::Params& params) :
        SST::Component(cid),
        out_("matching_schedule_controller[@f:@l:@p] ", 0, 0, SST::Output::STDOUT)
    {
        state_key_ = params.find<std::string>("state_key", "");
        schedule_file_ = params.find<std::string>("schedule_file", "");
        const bool has_ocs_radix = params.contains("ocs_radix");
        const bool has_radix = params.contains("radix");
        const bool has_port_count = params.contains("port_count");
        if ( has_ocs_radix ) {
            ocs_radix_ = params.find<int>("ocs_radix");
            radix_ = params.find<int>("port_count", ocs_radix_ * 2);
            if ( has_radix && params.find<int>("radix") != radix_ ) {
                out_.fatal(CALL_INFO, -1,
                    "legacy radix=%d does not match port_count=%d\n",
                    params.find<int>("radix"), radix_);
            }
        } else {
            radix_ = has_port_count ? params.find<int>("port_count") : params.find<int>("radix", 4);
            if ( has_radix && has_port_count && params.find<int>("radix") != radix_ ) {
                out_.fatal(CALL_INFO, -1,
                    "radix=%d does not match port_count=%d\n",
                    params.find<int>("radix"), radix_);
            }
            ocs_radix_ = radix_ / 2;
        }
        verbose_ = params.find<int>("verbose", 0) != 0;
        const double latency_ns = params.find<double>(
            "reconfiguration_latency_ns", 0.0);
        if ( !std::isfinite(latency_ns) || latency_ns < 0.0 ) {
            out_.fatal(CALL_INFO, -1,
                "reconfiguration_latency_ns must be finite and non-negative, got %g\n",
                latency_ns);
        }
        const long double latency_ps =
            static_cast<long double>(latency_ns) * 1000.0L;
        if ( latency_ps >
             static_cast<long double>(std::numeric_limits<SST::SimTime_t>::max()) ) {
            out_.fatal(CALL_INFO, -1,
                "reconfiguration_latency_ns=%g overflows the 1ps controller timebase\n",
                latency_ns);
        }
        reconfiguration_latency_ps_ =
            static_cast<SST::SimTime_t>(std::llround(latency_ps));
        if ( radix_ <= 0 || (radix_ % 2) != 0 ) {
            out_.fatal(CALL_INFO, -1, "radix must be positive and even, got %d\n", radix_);
        }
        if ( ocs_radix_ <= 0 || radix_ != ocs_radix_ * 2 ) {
            out_.fatal(CALL_INFO, -1,
                "ocs_radix=%d implies port_count/radix=%d, got %d\n",
                ocs_radix_, ocs_radix_ * 2, radix_);
        }
        if ( state_key_.empty() ) out_.fatal(CALL_INFO, -1, "state_key is required\n");
        if ( schedule_file_.empty() ) out_.fatal(CALL_INFO, -1, "schedule_file is required\n");

        base_tc_ = registerTimeBase("1ps", false);
        self_link_ = configureSelfLink(
            "matching_schedule_controller_self", base_tc_,
            new SST::Event::Handler<MatchingScheduleController, &MatchingScheduleController::handle_self>(this));

        load_schedule();
    }

    void setup() override
    {
        SwitchState state = StateManager::get(state_key_);
        state.has_future_reconfiguration = !schedule_.empty();
        state.next_reconfiguration_start_time_ps =
            schedule_.empty() ? 0 : schedule_.front().time_ps;
        StateManager::set(state_key_, state);

        for ( size_t index = 0; index < schedule_.size(); ++index ) {
            const auto& item = schedule_[index];
            const bool has_future = index + 1 < schedule_.size();
            const SST::SimTime_t next_start_ps =
                has_future ? schedule_[index + 1].time_ps : 0;
            self_link_->send(
                item.time_ps,
                new MatchingScheduleEvent(
                    item.assignment,
                    false,
                    has_future,
                    next_start_ps));
        }
    }

private:
    struct ScheduleItem
    {
        SST::SimTime_t time_ps = 0;
        std::vector<int> assignment;
    };

    std::vector<int> parse_pair_matching(const std::string& text, int lineno)
    {
        std::vector<int> assignment(radix_, -1);
        for ( const auto& pair_text : split(text, ';') ) {
            if ( pair_text.empty() ) continue;
            auto dash = pair_text.find('-');
            if ( dash == std::string::npos ) {
                out_.fatal(CALL_INFO, -1, "%s:%d: expected a-b pair in matching '%s'\n",
                    schedule_file_.c_str(), lineno, text.c_str());
            }
            int a = std::stoi(trim(pair_text.substr(0, dash)));
            int b = std::stoi(trim(pair_text.substr(dash + 1)));
            if ( a < 0 || a >= radix_ || b < 0 || b >= radix_ || a == b ||
                 assignment[a] != -1 || assignment[b] != -1 ) {
                out_.fatal(CALL_INFO, -1, "%s:%d: invalid matching pair '%s'\n",
                    schedule_file_.c_str(), lineno, pair_text.c_str());
            }
            assignment[a] = b;
            assignment[b] = a;
        }
        return assignment;
    }

    void validate_matching(const std::vector<int>& assignment, int lineno)
    {
        if ( static_cast<int>(assignment.size()) != radix_ ) {
            out_.fatal(CALL_INFO, -1, "%s:%d: matching length %zu != radix=%d\n",
                schedule_file_.c_str(), lineno, assignment.size(), radix_);
        }
        for ( int i = 0; i < radix_; ++i ) {
            int j = assignment[i];
            if ( j < 0 || j >= radix_ || j == i || assignment[j] != i ) {
                out_.fatal(CALL_INFO, -1, "%s:%d: invalid symmetric matching at port %d -> %d\n",
                    schedule_file_.c_str(), lineno, i, j);
            }
        }
    }

    std::vector<int> parse_matching(const std::string& text, int lineno)
    {
        std::vector<int> assignment;
        if ( text.find('-') != std::string::npos ) {
            assignment = parse_pair_matching(text, lineno);
        } else {
            assignment = parse_vector_matching(text);
        }
        validate_matching(assignment, lineno);
        return assignment;
    }

    void load_schedule()
    {
        std::ifstream f(schedule_file_);
        if ( !f.is_open() ) {
            out_.fatal(CALL_INFO, -1, "cannot open schedule_file: %s\n", schedule_file_.c_str());
        }

        std::string raw;
        int lineno = 0;
        SST::SimTime_t prior_time_ps = 0;
        bool have_prior = false;
        while ( std::getline(f, raw) ) {
            ++lineno;
            std::string line = raw.substr(0, raw.find('#'));
            line = trim(line);
            if ( line.empty() ) continue;
            if ( line.rfind("time", 0) == 0 || line.rfind("Time", 0) == 0 ) continue;

            auto comma = line.find(',');
            if ( comma == std::string::npos ) {
                out_.fatal(CALL_INFO, -1, "%s:%d: expected time_ns,matching\n",
                    schedule_file_.c_str(), lineno);
            }
            double time_ns = std::stod(trim(line.substr(0, comma)));
            if ( !std::isfinite(time_ns) || time_ns < 0.0 ) {
                out_.fatal(CALL_INFO, -1,
                    "%s:%d: time_ns must be finite and non-negative\n",
                    schedule_file_.c_str(), lineno);
            }
            std::string matching_text = trim(line.substr(comma + 1));
            ScheduleItem item;
            item.time_ps = static_cast<SST::SimTime_t>(
                std::llround(time_ns * 1000.0));
            if ( have_prior && item.time_ps < prior_time_ps ) {
                out_.fatal(CALL_INFO, -1,
                    "%s:%d: schedule times must be nondecreasing\n",
                    schedule_file_.c_str(), lineno);
            }
            item.assignment = parse_matching(matching_text, lineno);
            schedule_.push_back(item);
            prior_time_ps = item.time_ps;
            have_prior = true;
        }

        if ( schedule_.empty() ) {
            out_.fatal(CALL_INFO, -1, "%s: schedule is empty\n", schedule_file_.c_str());
        }
    }

    void handle_self(SST::Event* ev)
    {
        auto* sched = dynamic_cast<MatchingScheduleEvent*>(ev);
        if ( !sched ) {
            delete ev;
            return;
        }

        const SST::SimTime_t now_ps = getCurrentSimTime("1ps");
        SwitchState state = StateManager::get(state_key_);
        if ( sched->completion ) {
            if ( !state.reconfiguring ) {
                out_.fatal(CALL_INFO, -1,
                    "received a matching completion while the OCS is not reconfiguring\n");
            }
            state.assignment = sched->assignment;
            state.last_switch_time = now_ps;
            state.reconfiguring = false;
            state.reconfiguration_end_time_ps = now_ps;
            if ( pending_request_ ) {
                const auto target = std::move(pending_assignment_);
                pending_assignment_.clear();
                pending_request_ = false;
                state.reconfiguring = true;
                state.reconfiguration_start_time_ps = now_ps;
                state.reconfiguration_end_time_ps =
                    now_ps + reconfiguration_latency_ps_;
                state.has_future_reconfiguration = pending_has_future_;
                state.next_reconfiguration_start_time_ps = pending_next_start_ps_;
                StateManager::set(state_key_, state);
                self_link_->send(
                    reconfiguration_latency_ps_,
                    new MatchingScheduleEvent(target, true));
            }
            else {
                StateManager::set(state_key_, state);
            }
            if ( verbose_ ) {
                out_.output(
                    "installed matching at time_ps=%" PRIu64 "\n",
                    static_cast<uint64_t>(now_ps));
            }
            delete sched;
            return;
        }

        if ( state.reconfiguring ) {
            // Coalesce overlapping lifecycle updates: retain only the newest
            // target and begin it as soon as the in-flight transition commits.
            pending_assignment_ = sched->assignment;
            pending_request_ = true;
            pending_has_future_ = sched->has_future_reconfiguration;
            pending_next_start_ps_ = sched->next_reconfiguration_start_time_ps;
            state.has_future_reconfiguration = true;
            state.next_reconfiguration_start_time_ps =
                state.reconfiguration_end_time_ps;
            StateManager::set(state_key_, state);
            delete sched;
            return;
        }
        if ( reconfiguration_latency_ps_ == 0 ) {
            state.assignment = sched->assignment;
            state.last_switch_time = now_ps;
            state.reconfiguring = false;
            state.reconfiguration_start_time_ps = now_ps;
            state.reconfiguration_end_time_ps = now_ps;
            state.has_future_reconfiguration =
                sched->has_future_reconfiguration;
            state.next_reconfiguration_start_time_ps =
                sched->next_reconfiguration_start_time_ps;
            StateManager::set(state_key_, state);
            if ( verbose_ ) {
                out_.output(
                    "installed zero-latency matching at time_ps=%" PRIu64 "\n",
                    static_cast<uint64_t>(now_ps));
            }
            delete sched;
            return;
        }

        state.reconfiguring = true;
        state.reconfiguration_start_time_ps = now_ps;
        state.reconfiguration_end_time_ps = now_ps + reconfiguration_latency_ps_;
        state.has_future_reconfiguration =
            sched->has_future_reconfiguration;
        state.next_reconfiguration_start_time_ps =
            sched->next_reconfiguration_start_time_ps;
        StateManager::set(state_key_, state);
        self_link_->send(
            reconfiguration_latency_ps_,
            new MatchingScheduleEvent(sched->assignment, true));
        if ( verbose_ ) {
            out_.output(
                "started reconfiguration at time_ps=%" PRIu64
                " completion_time_ps=%" PRIu64 "\n",
                static_cast<uint64_t>(now_ps),
                state.reconfiguration_end_time_ps);
        }
        delete sched;
    }

    SST::Output out_;
    std::string state_key_;
    std::string schedule_file_;
    int radix_ = 4;
    int ocs_radix_ = 2;
    bool verbose_ = false;
    SST::SimTime_t reconfiguration_latency_ps_ = 0;
    SST::TimeConverter base_tc_;
    SST::Link* self_link_ = nullptr;
    std::vector<ScheduleItem> schedule_;
    bool pending_request_ = false;
    bool pending_has_future_ = false;
    SST::SimTime_t pending_next_start_ps_ = 0;
    std::vector<int> pending_assignment_;
};

} // namespace Reconfig
