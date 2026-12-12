#ifndef RECONFIG_SEGMENTED_TRACE_ENDPOINT_H
#define RECONFIG_SEGMENTED_TRACE_ENDPOINT_H

#include <sst/core/component.h>
#include <sst/core/event.h>
#include <sst/core/link.h>
#include <sst/core/output.h>
#include <sst/core/statapi/stataccumulator.h>
#include <sst/core/timeConverter.h>
#include <sst/core/unitAlgebra.h>
#include <sst/core/interfaces/simpleNetwork.h>

#include <cstdint>
#include <deque>
#include <queue>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>

namespace Reconfig {

class SegmentedTraceEndpoint : public SST::Component {
public:
    SST_ELI_REGISTER_COMPONENT(
        SegmentedTraceEndpoint,
        "reconfig",
        "segmented_trace_endpoint",
        SST_ELI_ELEMENT_VERSION(0, 0, 1),
        "Replay flow arrivals as segmented SimpleNetwork packets.",
        COMPONENT_CATEGORY_NETWORK)

    SST_ELI_DOCUMENT_PARAMS(
        {"id", "Endpoint id."},
        {"num_peers", "Number of endpoints."},
        {"trace_file", "CSV flow arrivals: time_ns,src,dst,size_bytes."},
        {"link_bw", "Endpoint link bandwidth."},
        {"buffer_size", "Default LinkControl buffer size.", "8MB"},
        {"tcp_mss", "NetBench simple_tcp TCP_MAX_SEGMENT_SIZE payload bytes.", "1380B"},
        {"tcp_header_size", "NetBench TCP header size.", "60B"},
        {"ip_header_size", "NetBench IP header size.", "60B"},
        {"packet_coalescing", "Number of NetBench TCP data packets represented by one SST request.", "1"},
        {"raw_event_size", "Payload bytes per SST request in raw mode. 0B preserves tcp_mss and packet_coalescing behavior.", "0B"},
        {"transport_mode", "raw or simple_tcp. simple_tcp models NetBench simple_dctcp handshake/window/ACK/SACK/ECE completion.", "raw"},
        {"tcp_initial_window_size", "Initial TCP congestion window bytes.", "4140B"},
        {"tcp_initial_slow_start_threshold", "Initial TCP slow-start threshold bytes.", "41400B"},
        {"tcp_max_window_size", "Maximum TCP window bytes.", "1073741824B"},
        {"tcp_loss_window_size", "Loss window bytes.", "1380B"},
        {"tcp_rto_ns", "Retransmission timeout in nanoseconds. 0 disables retransmission.", "1000000"},
        {"tcp_minimum_rto_ns", "Minimum dynamic retransmission timeout in nanoseconds.", "1000000"},
        {"dctcp_weight_new_estimation", "DCTCP alpha gain g. Matches NetBench DCTCP_WEIGHT_NEW_ESTIMATION.", "0.0625"},
        {"tcp_clock_on_enqueue", "Start TCP departure/RTO clocks when the packet is enqueued by the socket, matching NetBench Packet construction time.", "false"},
        {"end_time", "Absolute simulation end time."},
        {"end_when_all_flows_complete", "End after every traced flow has a completion record instead of waiting for end_time.", "false"},
        {"drain_time", "End time if end_time is not set: last flow time + drain_time.", "10us"},
        {"flow_stats", "CSV file written by flow_stats_writer_id.", ""},
        {"flow_stats_writer_id", "Endpoint id that writes flow_stats.", "0"},
        {"debug_endpoint_id", "Endpoint id to print injection debug for; -1 disables.", "-1"}
    )

    SST_ELI_DOCUMENT_PORTS(
        {"rtr", "Port that hooks up to the router.", {"merlin.RtrEvent", "merlin.credit_event"}}
    )

    SST_ELI_DOCUMENT_SUBCOMPONENT_SLOTS(
        {"networkIF", "Network interface", "SST::Interfaces::SimpleNetwork"}
    )

    SST_ELI_DOCUMENT_STATISTICS(
        {"tcp_retransmits", "Count TCP SYN/SYN+ACK/data retransmissions issued by this endpoint.", "packets", 1}
    )

    SegmentedTraceEndpoint(SST::ComponentId_t cid, SST::Params& params);
    ~SegmentedTraceEndpoint() override;

    void init(unsigned int phase) override;
    void setup() override;
    void finish() override;
    void release_after_global_completion();

private:
    struct PacketRow {
        SST::SimTime_t time_ps;
        int dst;
        uint64_t size_bits;
        int flow_id;
        bool head;
        bool tail;
    };

    enum class TransportMode {
        Raw,
        SimpleTcp
    };

    enum class TcpKind : uint8_t {
        Syn,
        SynAck,
        Ack,
        Data
    };

    enum class RtoKind : uint8_t {
        Syn,
        SynAck,
        Data
    };

    struct AckRange {
        uint64_t low = 0;
        uint64_t high = 0;
    };

    class TcpPayload : public SST::Event {
    public:
        TcpKind kind = TcpKind::Data;
        uint64_t seq = 0;
        uint64_t ack = 0;
        uint64_t data_bytes = 0;
        SST::SimTime_t departure_time_ps = 0;
        SST::SimTime_t echo_departure_time_ps = 0;
        bool ecn = false;
        bool ece = false;
        std::vector<uint64_t> sack_low;
        std::vector<uint64_t> sack_high;

        TcpPayload() = default;
        TcpPayload(TcpKind kind, uint64_t seq, uint64_t ack, uint64_t data_bytes, bool ece = false) :
            kind(kind),
            seq(seq),
            ack(ack),
            data_bytes(data_bytes),
            ece(ece)
        {}

        Event* clone() override { return new TcpPayload(*this); }
        void serialize_order(SST::Core::Serialization::serializer& ser) override;

    private:
        ImplementSerializable(Reconfig::SegmentedTraceEndpoint::TcpPayload)
    };

    struct FlowMeta {
        int src = -1;
        int dst = -1;
        uint64_t size_bytes = 0;
        SST::SimTime_t start_ps = 0;
        uint32_t expected_packets = 0;
        uint32_t received_packets = 0;
        SST::SimTime_t finish_ps = 0;
    };

    struct OutstandingSeg {
        uint64_t seq = 0;
        SST::SimTime_t send_time_ps = 0;
        uint32_t retx_count = 0;
    };

    struct RtoEntry {
        SST::SimTime_t due_ps = 0;
        int flow_id = -1;
        RtoKind kind = RtoKind::Data;
        uint64_t seq = 0;
        SST::SimTime_t send_time_ps = 0;
    };

    struct RtoEntryCompare {
        bool operator()(const RtoEntry& lhs, const RtoEntry& rhs) const
        {
            return lhs.due_ps > rhs.due_ps;
        }
    };

    struct SenderState {
        bool started = false;
        bool established = false;
        bool complete = false;
        bool syn_outstanding = false;
        bool first_rtt_measurement = true;
        uint64_t send_unack = 0;
        uint64_t send_next = 0;
        SST::SimTime_t syn_send_time_ps = 0;
        SST::SimTime_t round_trip_timeout_ps = 0;
        double smooth_rtt_ps = 0.0;
        double rtt_variation_ps = 0.0;
        double congestion_window = 0.0;
        double slow_start_threshold = 0.0;
        double dctcp_alpha_fraction = 0.0;
        uint64_t dctcp_total_bytes = 0;
        uint64_t dctcp_marked_bytes = 0;
        uint64_t dctcp_alpha_update_window = 0;
        std::vector<OutstandingSeg> outstanding;
        std::set<uint64_t> acknowledged_seg_start_seq_numbers;
    };

    struct ReceiverState {
        bool established = false;
        bool syn_ack_outstanding = false;
        uint64_t receive_next = 0;
        uint64_t send_next = 0;
        SST::SimTime_t syn_ack_send_time_ps = 0;
        std::vector<AckRange> selective_ack_ranges;
    };

    struct PendingPacket {
        int dst = -1;
        uint64_t size_bits = 0;
        int flow_id = -1;
        TcpKind kind = TcpKind::Data;
        uint64_t seq = 0;
        uint64_t ack = 0;
        uint64_t data_bytes = 0;
        SST::SimTime_t departure_time_ps = 0;
        SST::SimTime_t echo_departure_time_ps = 0;
        bool ece = false;
        std::vector<AckRange> selective_ack_ranges;
        bool head = false;
        bool tail = false;
    };

    int id = -1;
    int num_peers = 0;
    int flow_stats_writer_id = 0;
    int debug_endpoint_id = -1;
    uint64_t tcp_mss_bytes = 0;
    uint64_t tcp_header_bytes = 0;
    uint64_t ip_header_bytes = 0;
    uint32_t packet_coalescing = 1;
    uint64_t raw_event_size_bytes = 0;
    uint64_t n_sent = 0;
    uint64_t n_recv = 0;
    size_t next_idx = 0;
    size_t next_flow_start_idx = 0;
    bool has_explicit_end_time = false;
    bool reached_configured_end = false;
    bool end_when_all_flows_complete = false;
    bool early_completion_released = false;
    bool flow_stats_written = false;
    bool tcp_clock_on_enqueue = false;
    TransportMode transport_mode = TransportMode::Raw;

    std::vector<PacketRow> rows;
    std::vector<int> local_flow_start_order;
    std::deque<PendingPacket> pending_packets;
    std::unordered_map<int, FlowMeta> flows;
    std::unordered_map<int, SenderState> senders;
    std::unordered_map<int, ReceiverState> receivers;
    std::priority_queue<RtoEntry, std::vector<RtoEntry>, RtoEntryCompare> rto_queue;
    std::string flow_stats_path;
    uint64_t tcp_initial_window_bytes = 0;
    uint64_t tcp_initial_ssthresh_bytes = 0;
    uint64_t tcp_max_window_bytes = 0;
    uint64_t tcp_loss_window_bytes = 0;
    SST::SimTime_t tcp_rto_ps = 0;
    SST::SimTime_t tcp_minimum_rto_ps = 0;
    SST::SimTime_t next_rto_wake_ps = 0;
    double dctcp_weight_new = 0.0625;
    double dctcp_weight_old = 0.9375;
    double tcp_mss_bytes_squared = 0.0;
    uint64_t n_retransmits = 0;
    Statistic<uint64_t>* tcp_retransmits_stat = nullptr;

    SST::TimeConverter base_tc;
    SST::Link* timing_link = nullptr;
    SST::Link* end_link = nullptr;
    SST::SimTime_t drain_time_ps = 0;
    SST::SimTime_t end_time_ps = 0;

    SST::Interfaces::SimpleNetwork* link_if = nullptr;
    SST::Interfaces::SimpleNetwork::HandlerBase* send_notify_functor = nullptr;
    SST::Interfaces::SimpleNetwork::HandlerBase* recv_notify_functor = nullptr;
    SST::Output out;

    void load_trace(const std::string& path);
    void fire(SST::Event* ev);
    void end_sim(SST::Event* ev);
    void progress_rows(SST::SimTime_t current_time);
    void progress_tcp(SST::SimTime_t current_time);
    void start_tcp_flow(int flow_id);
    void enqueue_tcp_packet(
        int dst,
        int flow_id,
        TcpKind kind,
        uint64_t seq,
        uint64_t ack,
        uint64_t data_bytes,
        bool ece = false,
        const std::vector<AckRange>& selective_ack_ranges = {});
    void send_pending_data(int flow_id);
    void handle_tcp_packet(int flow_id, const TcpPayload& packet);
    void handle_tcp_ack(int flow_id, const TcpPayload& packet);
    void update_round_trip_timeout(SenderState& sender, SST::SimTime_t echo_departure_time_ps);
    void update_dctcp_alpha(SenderState& sender, uint64_t acknowledged_bytes, bool ece);
    void halve_congestion_window(SenderState& sender);
    void add_selective_ack_range(ReceiverState& receiver, uint64_t low, uint64_t high);
    void advance_receive_next(ReceiverState& receiver, uint64_t ack);
    bool confirm_segment(SenderState& sender, uint64_t seq);
    void check_retransmits(SST::SimTime_t current_time);
    void schedule_rto_entry(
        int flow_id,
        RtoKind kind,
        uint64_t seq,
        SST::SimTime_t send_time_ps,
        SST::SimTime_t timeout_ps);
    void schedule_next_rto_check(SST::SimTime_t current_time);
    bool mark_tcp_packet_sent(const PendingPacket& packet, SST::SimTime_t current_time);
    uint64_t flow_segment_size(const FlowMeta& meta, uint64_t seq) const;
    void try_send_pending_packets(SST::SimTime_t current_time);
    void record_flow_completion(int flow_id, SST::SimTime_t finish_ps, uint32_t received_packets);
    void maybe_end_when_all_flows_complete(SST::SimTime_t current_time);
    bool send_notify(int vn);
    bool handle_receive(int vn);
    void write_flow_stats() const;
};

} // namespace Reconfig

#endif
