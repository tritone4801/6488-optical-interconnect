#include "reconfig_state.h"

namespace Reconfig {

std::mutex StateManager::mutex_;
std::unordered_map<std::string, SwitchState> StateManager::states_;

SwitchState
StateManager::get(const std::string& key)
{
    if ( key.empty() ) return {};
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = states_.find(key);
    if ( it == states_.end() ) return {};
    return it->second;
}

void
StateManager::set(const std::string& key, const SwitchState& state)
{
    if ( key.empty() ) return;
    std::lock_guard<std::mutex> lock(mutex_);
    states_[key] = state;
}

} // namespace Reconfig
