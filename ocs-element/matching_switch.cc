#include <sst/core/component.h>
#include <sst/core/event.h>
#include <sst/core/link.h>
#include <sst/core/output.h>
#include <sst/core/params.h>
#include <sst/core/unitAlgebra.h>

#include <cmath>
#include <cstdint>
#include <deque>
#include <limits>
#include <sstream>
#include <string>
#include <vector>

#include "reconfig_state.h"
#include "sst/elements/merlin/router.h"

namespace {

std::vector<int>
parse_ints(const std::string& text)
{
    std::vector<int> values;
    if ( text.empty() ) return values;
    std::stringstream ss(text);
    std::string tok;
    while ( std::getline(ss, tok, ',') ) {
        if ( !tok.empty() ) values.push_back(std::stoi(tok));
    }
    return values;
}

SST::SimTime_t
ns_to_ps(double ns, const char* parameter, SST::Output& out)
{
    if ( !std::isfinite(ns) || ns < 0.0 ) {
        out.fatal(CALL_INFO, -1,
            "%s must be finite and non-negative, got %g\n",
            parameter, ns);
    }
    const long double ps = static_cast<long double>(ns) * 1000.0L;
    if ( ps > static_cast<long double>(std::numeric_limits<SST::SimTime_t>::max()) ) {
        out.fatal(CALL_INFO, -1, "%s=%g ns overflows the 1ps timebase\n",
            parameter, ns);
    }
    return static_cast<SST::SimTime_t>(std::llround(ps));
}

} // namespace

namespace Reconfig {

class MatchingSwitch : public SST::Component
{
public:
    SST_ELI_REGISTER_COMPONENT(
        MatchingSwitch,
        "reconfig",
        "matching_switch",
        SST_ELI_ELEMENT_VERSION(0, 0, 1),
        "Symmetric optical circuit switch with one active peer per port.",
        COMPONENT_CATEGORY_NETWORK
    )

    SST_ELI_DOCUMENT_PARAMS(
        {"switch_id", "Integer id for logging.", "0"},
        {"state_key", "Shared StateManager key used for runtime matching updates."},
        {"ocs_radix", "Number of active lightpaths/pairs. The total port count is 2 * ocs_radix."},
        {"radix", "Legacy alias for the total router-facing port count. Must equal 2 * ocs_radix when both are set.", "4"},
        {"port_count", "Explicit total router-facing port count. Must equal 2 * ocs_radix when both are set."},
        {"link_bw", "Switch port bandwidth reported during init.", "100Gb/s"},
        {"total_throughput", "Total OCS throughput cap. Must be at least ocs_radix * link_bw."},
        {"forwarding_latency_ns", "Internal data-plane traversal delay, excluding router-to-OCS link propagation.", "0"},
        {"initial_matching", "Comma-separated peer port per port, e.g. 1,0,3,2."},
        {"peer_router_ids", "Comma-separated router id connected to each switch port."},
        {"peer_router_ports", "Comma-separated router port connected to each switch port."},
        {"verbose", "Emit startup logging.", "0"},
    )

    SST_ELI_DOCUMENT_PORTS(
        {"p%(radix)d", "Router-facing switch ports.", {"merlin.RtrEvent", "merlin.credit_event"}}
    )

    MatchingSwitch(SST::ComponentId_t cid, SST::Params& params) :
        SST::Component(cid),
        out_("matching_switch[@f:@l:@p] ", 0, 0, SST::Output::STDOUT)
    {
        switch_id_ = params.find<int>("switch_id", 0);
        state_key_ = params.find<std::string>("state_key", "");
        const bool has_ocs_radix = params.contains("ocs_radix");
        const bool has_radix = params.contains("radix");
        const bool has_port_count = params.contains("port_count");
        if ( has_ocs_radix ) {
            ocs_radix_ = params.find<int>("ocs_radix");
            radix_ = params.find<int>("port_count", ocs_radix_ * 2);
            if ( has_radix && params.find<int>("radix") != radix_ ) {
                out_.fatal(CALL_INFO, -1,
                    "matching_switch[%d]: legacy radix=%d does not match port_count=%d\n",
                    switch_id_, params.find<int>("radix"), radix_);
            }
        } else {
            radix_ = has_port_count ? params.find<int>("port_count") : params.find<int>("radix", 4);
            if ( has_radix && has_port_count && params.find<int>("radix") != radix_ ) {
                out_.fatal(CALL_INFO, -1,
                    "matching_switch[%d]: radix=%d does not match port_count=%d\n",
                    switch_id_, params.find<int>("radix"), radix_);
            }
            ocs_radix_ = radix_ / 2;
        }
        verbose_ = params.find<int>("verbose", 0) != 0;
        if ( radix_ <= 0 || (radix_ % 2) != 0 ) {
            out_.fatal(CALL_INFO, -1,
                "matching_switch[%d]: radix must be positive and even, got %d\n",
                switch_id_, radix_);
        }
        if ( ocs_radix_ <= 0 || radix_ != ocs_radix_ * 2 ) {
            out_.fatal(CALL_INFO, -1,
                "matching_switch[%d]: ocs_radix=%d implies port_count/radix=%d, got %d\n",
                switch_id_, ocs_radix_, ocs_radix_ * 2, radix_);
        }
        link_bw_ = params.find<SST::UnitAlgebra>("link_bw", SST::UnitAlgebra("100Gb/s"));
        if ( link_bw_.hasUnits("B/s") ) link_bw_ *= SST::UnitAlgebra("8b/B");
        total_throughput_ = params.find<SST::UnitAlgebra>("total_throughput", link_bw_ * ocs_radix_);
        if ( total_throughput_.hasUnits("B/s") ) total_throughput_ *= SST::UnitAlgebra("8b/B");
        SST::UnitAlgebra required_throughput = link_bw_ * ocs_radix_;
        if ( required_throughput > total_throughput_ ) {
            std::string required = required_throughput.toStringBestSI();
            std::string total = total_throughput_.toStringBestSI();
            out_.fatal(CALL_INFO, -1,
                "matching_switch[%d]: ocs_radix * link_bw requires %s, exceeding total_throughput=%s\n",
                switch_id_, required.c_str(), total.c_str());
        }
        forwarding_latency_ps_ = ns_to_ps(
            params.find<double>("forwarding_latency_ns", 0.0),
            "forwarding_latency_ns", out_);

        peer_ids_ = parse_ints(params.find<std::string>("peer_router_ids", ""));
        peer_ports_ = parse_ints(params.find<std::string>("peer_router_ports", ""));
        matching_ = parse_ints(params.find<std::string>("initial_matching", ""));
        if ( matching_.empty() ) {
            matching_.resize(radix_, -1);
            for ( int i = 0; i + 1 < radix_; i += 2 ) {
                matching_[i] = i + 1;
                matching_[i + 1] = i;
            }
        }

        if ( static_cast<int>(peer_ids_.size()) != radix_ ||
             static_cast<int>(peer_ports_.size()) != radix_ ) {
            out_.fatal(CALL_INFO, -1,
                "matching_switch[%d]: peer id/port list length must equal radix=%d\n",
                switch_id_, radix_);
        }
        validate_matching(matching_);

        links_.reserve(radix_);
        pending_.resize(radix_);
        return_credit_ports_.resize(radix_);
        for ( int i = 0; i < radix_; ++i ) {
            std::string port = "p" + std::to_string(i);
            links_.push_back(configureLink(port, "1ps",
                new SST::Event::Handler<MatchingSwitch, &MatchingSwitch::handle_port, int>(this, i)));
        }

        SwitchState state;
        state.assignment = matching_;
        state.peer_scheduler_ids = peer_ids_;
        StateManager::set(state_key_, state);

        if ( verbose_ ) {
            out_.output("matching_switch[%d] constructed ocs_radix=%d radix=%d state_key=%s\n",
                switch_id_, ocs_radix_, radix_, state_key_.c_str());
        }
    }

    void init(unsigned int phase) override
    {
        if ( phase == 0 ) {
            for ( int i = 0; i < radix_; ++i ) {
                int peer_port = matching_[i];
                send_peer_init(links_[i], peer_ids_[peer_port], peer_ports_[peer_port]);
            }
            drain_init_reports();
        } else {
            relay_untimed(true);
        }
        SST::Component::init(phase);
    }

    void complete(unsigned int phase) override
    {
        relay_untimed(false);
        SST::Component::complete(phase);
    }

private:
    void validate_matching(const std::vector<int>& matching)
    {
        if ( static_cast<int>(matching.size()) != radix_ ) {
            out_.fatal(CALL_INFO, -1,
                "matching_switch[%d]: matching length %zu != radix=%d\n",
                switch_id_, matching.size(), radix_);
        }
        for ( int i = 0; i < radix_; ++i ) {
            int j = matching[i];
            if ( j < 0 || j >= radix_ || j == i || matching[j] != i ) {
                out_.fatal(CALL_INFO, -1,
                    "matching_switch[%d]: invalid symmetric matching at port %d -> %d\n",
                    switch_id_, i, j);
            }
        }
    }

    void refresh_matching_from_state()
    {
        auto state = StateManager::get(state_key_);
        if ( state.assignment.empty() ) return;
        validate_matching(state.assignment);
        matching_ = state.assignment;
    }

    void send_peer_init(SST::Link* link, int peer_router, int peer_port)
    {
        auto* bw = new SST::Merlin::RtrInitEvent();
        bw->command = SST::Merlin::RtrInitEvent::REPORT_BW;
        bw->ua_value = link_bw_;
        link->sendUntimedData(bw);

        auto* rid = new SST::Merlin::RtrInitEvent();
        rid->command = SST::Merlin::RtrInitEvent::REPORT_ID;
        rid->int_value = peer_router;
        link->sendUntimedData(rid);

        auto* rport = new SST::Merlin::RtrInitEvent();
        rport->command = SST::Merlin::RtrInitEvent::REPORT_PORT;
        rport->int_value = peer_port;
        link->sendUntimedData(rport);
    }

    bool is_router_report(const SST::Merlin::RtrInitEvent* ev) const
    {
        return ev->command == SST::Merlin::RtrInitEvent::REPORT_BW ||
               ev->command == SST::Merlin::RtrInitEvent::REPORT_ID ||
               ev->command == SST::Merlin::RtrInitEvent::REPORT_PORT;
    }

    void drain_init_reports()
    {
        for ( int i = 0; i < radix_; ++i ) {
            while ( auto* ev = links_[i]->recvUntimedData() ) {
                if ( auto* init = dynamic_cast<SST::Merlin::RtrInitEvent*>(ev) ) {
                    if ( is_router_report(init) ) {
                        delete ev;
                        continue;
                    }
                }
                pending_[i].push_back(ev);
            }
        }
    }

    void forward_pending()
    {
        refresh_matching_from_state();
        for ( int i = 0; i < radix_; ++i ) {
            int out_port = matching_[i];
            for ( auto* ev : pending_[i] ) links_[out_port]->sendUntimedData(ev);
            pending_[i].clear();
        }
    }

    void relay_untimed(bool drop_router_reports)
    {
        forward_pending();
        for ( int i = 0; i < radix_; ++i ) {
            while ( auto* ev = links_[i]->recvUntimedData() ) {
                if ( drop_router_reports ) {
                    if ( auto* init = dynamic_cast<SST::Merlin::RtrInitEvent*>(ev) ) {
                        if ( is_router_report(init) ) {
                            delete ev;
                            continue;
                        }
                    }
                }
                refresh_matching_from_state();
                links_[matching_[i]]->sendUntimedData(ev);
            }
        }
    }

    void handle_port(SST::Event* ev, int in_port)
    {
        auto* base = dynamic_cast<SST::Merlin::BaseRtrEvent*>(ev);
        if ( !base ) {
            out_.fatal(CALL_INFO, -1,
                "matching_switch[%d]: received a non-Merlin event on port %d\n",
                switch_id_, in_port);
        }

        // A link credit belongs to the packet that consumed the transmitter
        // credit, not to the OCS circuit that happens to be active when the
        // credit returns.  Remember every data packet's ingress port on the
        // selected egress.  This keeps the credit path stream-safe when a
        // matching changes after the packet crossed the OCS but before the
        // downstream scheduler admits it.
        if ( base->getType() == SST::Merlin::BaseRtrEvent::CREDIT ) {
            if ( return_credit_ports_[in_port].empty() ) {
                out_.fatal(CALL_INFO, -1,
                    "matching_switch[%d]: runtime credit on port %d has no "
                    "outstanding packet\n",
                    switch_id_, in_port);
            }
            const int return_port = return_credit_ports_[in_port].front();
            return_credit_ports_[in_port].pop_front();
            links_[return_port]->send(forwarding_latency_ps_, ev);
            return;
        }

        if ( base->getType() != SST::Merlin::BaseRtrEvent::INTERNAL ) {
            out_.fatal(CALL_INFO, -1,
                "matching_switch[%d]: unsupported runtime event type %d on "
                "port %d\n",
                switch_id_, static_cast<int>(base->getType()), in_port);
        }
        refresh_matching_from_state();
        const int out_port = matching_[in_port];
        return_credit_ports_[out_port].push_back(in_port);
        links_[out_port]->send(forwarding_latency_ps_, ev);
    }

    SST::Output out_;
    int switch_id_ = 0;
    std::string state_key_;
    int radix_ = 4;
    int ocs_radix_ = 2;
    bool verbose_ = false;
    SST::UnitAlgebra link_bw_;
    SST::UnitAlgebra total_throughput_;
    SST::SimTime_t forwarding_latency_ps_ = 0;

    std::vector<int> peer_ids_;
    std::vector<int> peer_ports_;
    std::vector<int> matching_;
    std::vector<SST::Link*> links_;
    std::vector<std::vector<SST::Event*>> pending_;
    std::vector<std::deque<int>> return_credit_ports_;
};

} // namespace Reconfig
