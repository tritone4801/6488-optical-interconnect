// e6488.torus_bw: 3D torus, one bonded link per direction, ports grouped "x","y","z","host" so that
// hr_router can give each dimension its own bandwidth ("link_bw:x" etc.). This models fiber-level
// bandwidth steering (design O): the OCS assigns n_d fibers to dimension d, and the n_d fibers of a
// direction are bonded into one logical link of n_d x B_fiber.
//
// Port layout (same as merlin.torus with width 1x1x1, local_ports 1):
//   0:+x 1:-x 2:+y 3:-y 4:+z 5:-z 6:host
// Routing: dimension order (x, y, z), shortest direction; distance-k/2 ties alternate by source parity.
// Deadlock freedom: 2 VCs per VN with a dateline on each ring's wrap link.
#include <sst/core/params.h>
#include <sst/core/subcomponent.h>
#include <string>
#include <vector>
#include <sstream>
#include "sst/elements/merlin/router.h"

namespace SST {
namespace Merlin {

class topo_torus_bw : public Topology
{
public:
    SST_ELI_REGISTER_SUBCOMPONENT(topo_torus_bw, "e6488", "torus_bw", SST_ELI_ELEMENT_VERSION(0, 1, 0),
        "3D torus with per-dimension logical port groups (x, y, z, host) for per-dimension link bandwidth.",
        SST::Merlin::Topology)

    SST_ELI_DOCUMENT_PARAMS(
        {"torus.shape", "Torus shape, e.g. 4x4x4.", "4x4x4"},
        {"torus.width", "Must be 1x1x1 (bandwidth is set per dimension instead).", "1x1x1"},
        {"torus.local_ports", "Must be 1.", "1"},
    )

    topo_torus_bw(ComponentId_t cid, Params& params, int num_ports, int rtr_id, int num_vns) :
        Topology(cid), num_ports_(num_ports), rtr_id_(rtr_id), num_vns_(num_vns)
    {
        std::string shape = params.find<std::string>("torus.shape", params.find<std::string>("shape", "4x4x4"));
        std::stringstream ss(shape); std::string tok;
        while ( std::getline(ss, tok, 'x') ) k_.push_back(std::stoi(tok));
        if ( k_.size() != 3 ) output.fatal(CALL_INFO, -1, "torus_bw: shape must be 3D\n");
        if ( params.find<std::string>("torus.width", params.find<std::string>("width", "1x1x1")) != "1x1x1" )
            output.fatal(CALL_INFO, -1, "torus_bw: width must be 1x1x1\n");
        if ( params.find<int>("torus.local_ports", params.find<int>("local_ports", 1)) != 1 || num_ports_ != 7 )
            output.fatal(CALL_INFO, -1, "torus_bw: needs local_ports 1 and 7 router ports (got %d)\n", num_ports_);
        coords(rtr_id_, my_);
    }

    void coords(int id, int* c) const { c[0] = id % k_[0]; c[1] = (id / k_[0]) % k_[1]; c[2] = id / (k_[0] * k_[1]); }

    void route_packet(int UNUSED(port), int UNUSED(vc), internal_router_event* ev) override
    {
        int dest = ev->getDest();
        int d[3], s[3];
        coords(dest, d); coords(ev->getSrc(), s);
        int vn = ev->getVN();
        for ( int dim = 0; dim < 3; ++dim ) {
            if ( my_[dim] == d[dim] ) continue;
            int k = k_[dim];
            int fwd = (d[dim] - my_[dim] + k) % k;          // hops going +
            bool plus;
            if ( 2 * fwd < k ) plus = true;
            else if ( 2 * fwd > k ) plus = false;
            else plus = ((ev->getSrc() + dim) % 2) == 0;    // tie: balance between directions
            // dateline: wrap link of the ring is between k-1 and 0
            bool crossed = plus ? (my_[dim] < s[dim]) : (my_[dim] > s[dim]);
            bool wrap_now = plus ? (my_[dim] == k - 1) : (my_[dim] == 0);
            int vc = (crossed || wrap_now) ? 1 : 0;
            ev->setNextPort(2 * dim + (plus ? 0 : 1));
            ev->setVC(vn * 2 + vc);
            return;
        }
        ev->setNextPort(6);
        ev->setVC(vn * 2);
    }

    internal_router_event* process_input(RtrEvent* ev) override
    {
        auto* ire = new internal_router_event(ev);
        ire->setVC(ire->getVN() * 2);
        return ire;
    }

    // Untimed broadcast: spanning tree rooted at the source router (dimension-ordered rings, + direction).
    void routeUntimedData(int port, internal_router_event* ev, std::vector<int>& outPorts) override
    {
        if ( ev->getDest() != UNTIMED_BROADCAST_ADDR ) {
            route_packet(port, 0, ev);
            outPorts.push_back(ev->getNextPort());
            return;
        }
        int s[3]; coords(ev->getSrc(), s);
        int phase = -1;
        for ( int dim = 2; dim >= 0; --dim ) if ( my_[dim] != s[dim] ) { phase = dim; break; }
        for ( int dim = (phase < 0 ? 0 : phase); dim < 3; ++dim ) {
            if ( k_[dim] < 2 ) continue;
            if ( (my_[dim] + 1) % k_[dim] != s[dim] ) outPorts.push_back(2 * dim);
        }
        if ( port != 6 ) outPorts.push_back(6);
    }

    internal_router_event* process_UntimedData_input(RtrEvent* ev) override { return new internal_router_event(ev); }

    PortState getPortState(int port) const override
    {
        if ( port < 0 || port >= num_ports_ ) return UNCONNECTED;
        return port < 6 ? R2R : R2N;
    }

    std::string getPortLogicalGroup(int port) const override
    {
        static const char* g[] = {"x", "x", "y", "y", "z", "z", "host"};
        return (port >= 0 && port < 7) ? g[port] : "";
    }

    std::pair<int,int> getDeliveryPortForEndpointID(int ep_id) override
    {
        return ep_id == rtr_id_ ? std::make_pair(rtr_id_, 6) : std::make_pair(-1, -1);
    }

    int getEndpointID(int port) override { return port == 6 ? rtr_id_ : -1; }

    void getVCsPerVN(std::vector<int>& vcs_per_vn) override { for ( int i = 0; i < num_vns_; ++i ) vcs_per_vn[i] = 2; }

private:
    int num_ports_, rtr_id_, num_vns_;
    std::vector<int> k_;
    int my_[3];
};

} // namespace Merlin
} // namespace SST
