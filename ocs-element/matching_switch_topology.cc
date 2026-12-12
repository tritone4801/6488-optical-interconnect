#include <sst/core/params.h>
#include <sst/core/subcomponent.h>

#include <string>
#include <vector>

#include "sst/elements/merlin/router.h"

namespace SST {
namespace Merlin {

class topo_matching_switch_endpoint : public Topology
{
public:
    SST_ELI_REGISTER_SUBCOMPONENT(
        topo_matching_switch_endpoint,
        "reconfig",
        "matching_switch_endpoint",
        SST_ELI_ELEMENT_VERSION(0, 0, 1),
        "Endpoint router topology for a single external matching switch.",
        SST::Merlin::Topology
    )

    SST_ELI_DOCUMENT_PARAMS(
        {"custom.num_ports", "Total router ports.", "2"},
        {"custom.num_endpoints", "Total endpoint count.", "4"},
        {"custom.endpoint_port_start", "Index of the local endpoint port.", "1"},
        {"custom.local_endpoint_id_start", "Endpoint id attached to this router."},
        {"custom.switch_port", "Router port connected to the matching switch.", "0"},
    )

    topo_matching_switch_endpoint(ComponentId_t cid, Params& params, int num_ports, int UNUSED(rtr_id), int num_vns) :
        Topology(cid),
        num_ports_(num_ports),
        num_vns_(num_vns)
    {
        num_endpoints_ = params.find<int>("custom.num_endpoints", 4);
        endpoint_port_start_ = params.find<int>("custom.endpoint_port_start", 1);
        local_endpoint_id_start_ = params.find<int>("custom.local_endpoint_id_start", -1);
        switch_port_ = params.find<int>("custom.switch_port", 0);
        if ( num_ports_ <= endpoint_port_start_ || switch_port_ < 0 || switch_port_ >= endpoint_port_start_ ) {
            output.fatal(CALL_INFO, -1, "matching_switch_endpoint invalid port layout\n");
        }
        if ( local_endpoint_id_start_ < 0 || local_endpoint_id_start_ >= num_endpoints_ ) {
            output.fatal(CALL_INFO, -1, "matching_switch_endpoint invalid local endpoint id %d\n",
                local_endpoint_id_start_);
        }
    }

    void route_packet(int UNUSED(port), int UNUSED(vc), internal_router_event* ev) override
    {
        int dest = ev->getDest();
        if ( dest < 0 || dest >= num_endpoints_ ) {
            output.fatal(CALL_INFO, -1,
                "matching_switch_endpoint destination %d out of range [0,%d)\n",
                dest, num_endpoints_);
        }
        ev->setNextPort(dest == local_endpoint_id_start_ ? endpoint_port_start_ : switch_port_);
    }

    internal_router_event* process_input(RtrEvent* ev) override
    {
        auto* ire = new internal_router_event(ev);
        ire->setVC(ire->getVN());
        return ire;
    }

    void routeUntimedData(int port, internal_router_event* ev, std::vector<int>& outPorts) override
    {
        if ( ev->getDest() == UNTIMED_BROADCAST_ADDR ) {
            for ( int i = 0; i < num_ports_; ++i ) {
                if ( i != port ) outPorts.push_back(i);
            }
            return;
        }
        route_packet(port, 0, ev);
        outPorts.push_back(ev->getNextPort());
    }

    internal_router_event* process_UntimedData_input(RtrEvent* ev) override
    {
        return new internal_router_event(ev);
    }

    PortState getPortState(int port) const override
    {
        if ( port < 0 || port >= num_ports_ ) return UNCONNECTED;
        if ( port < endpoint_port_start_ ) return R2R;
        return R2N;
    }

    std::string getPortLogicalGroup(int port) const override
    {
        if ( port == switch_port_ ) return "switch";
        if ( port == endpoint_port_start_ ) return "host";
        return "";
    }

    int getEndpointID(int port) override
    {
        if ( port != endpoint_port_start_ ) return -1;
        return local_endpoint_id_start_;
    }

    void getVCsPerVN(std::vector<int>& vcs_per_vn) override
    {
        for ( int i = 0; i < num_vns_; ++i ) {
            vcs_per_vn[i] = 1;
        }
    }

private:
    int num_ports_;
    int num_vns_;
    int num_endpoints_;
    int endpoint_port_start_;
    int local_endpoint_id_start_;
    int switch_port_;
};

} // namespace Merlin
} // namespace SST
