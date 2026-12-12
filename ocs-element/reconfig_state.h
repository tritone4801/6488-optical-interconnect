#ifndef RECONFIG_STATE_H
#define RECONFIG_STATE_H

#include <cstdint>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

namespace Reconfig {

// State of one optical circuit switch, shared by key: matching_schedule_controller writes the
// matching and matching_switch reads it.
struct SwitchState
{
    std::vector<int> assignment;          // peer port of every switch port
    std::vector<int> peer_scheduler_ids;  // router id attached to every switch port
    uint64_t last_switch_time = 0;
    bool reconfiguring = false;
    uint64_t reconfiguration_start_time_ps = 0;
    uint64_t reconfiguration_end_time_ps = 0;
    bool has_future_reconfiguration = false;
    uint64_t next_reconfiguration_start_time_ps = 0;
};

class StateManager
{
public:
    static SwitchState get(const std::string& key);
    static void set(const std::string& key, const SwitchState& state);

private:
    static std::mutex mutex_;
    static std::unordered_map<std::string, SwitchState> states_;
};

} // namespace Reconfig

#endif
