#include "segmented_trace_endpoint.h"

#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <cinttypes>
#include <cmath>
#include <fstream>
#include <limits>
#include <mutex>
#include <sstream>

using namespace SST;
using namespace SST::Interfaces;
using namespace Reconfig;

namespace {

std::unordered_map<int, SST::SimTime_t> g_flow_finish_ps;
std::unordered_map<int, uint32_t> g_flow_received_packets;
std::vector<SegmentedTraceEndpoint*> g_endpoints;
size_t g_expected_flow_count = 0;
bool g_all_flows_complete = false;
std::mutex g_completion_mutex;

uint64_t parse_bytes(const UnitAlgebra& value)
{
    if ( value.hasUnits("b") && !value.hasUnits("B") ) {
        return (value / UnitAlgebra("8b/B")).getRoundedValue();
    }
    if ( value.hasUnits("B") ) {
        return value.getRoundedValue();
    }
    return value.getRoundedValue();
}

}

void SegmentedTraceEndpoint::TcpPayload::serialize_order(SST::Core::Serialization::serializer& ser)
{
    SST::Event::serialize_order(ser);
    SST_SER(kind);
    SST_SER(seq);
    SST_SER(ack);
    SST_SER(data_bytes);
    SST_SER(departure_time_ps);
    SST_SER(echo_departure_time_ps);
    SST_SER(ecn);
    SST_SER(ece);
    SST_SER(sack_low);
    SST_SER(sack_high);
}

SegmentedTraceEndpoint::SegmentedTraceEndpoint(ComponentId_t cid, Params& params) : Component(cid)
{
    out.init(getName() + ": ", 0, 0, Output::STDOUT);

    id = params.find<int>("id", -1);
    num_peers = params.find<int>("num_peers", -1);
    if ( id < 0 ) out.fatal(CALL_INFO, -1, "id must be set\n");
    if ( num_peers <= 0 ) out.fatal(CALL_INFO, -1, "num_peers must be set\n");

    tcp_mss_bytes = parse_bytes(params.find<UnitAlgebra>("tcp_mss", "1380B"));
    tcp_header_bytes = parse_bytes(params.find<UnitAlgebra>("tcp_header_size", "60B"));
    ip_header_bytes = parse_bytes(params.find<UnitAlgebra>("ip_header_size", "60B"));
    packet_coalescing = params.find<uint32_t>("packet_coalescing", 1);
    raw_event_size_bytes = parse_bytes(params.find<UnitAlgebra>("raw_event_size", "0B"));
    std::string mode = params.find<std::string>("transport_mode", "raw");
    if ( mode == "raw" ) transport_mode = TransportMode::Raw;
    else if ( mode == "simple_tcp" ) transport_mode = TransportMode::SimpleTcp;
    else out.fatal(CALL_INFO, -1, "transport_mode must be raw or simple_tcp\n");
    if ( tcp_mss_bytes == 0 ) out.fatal(CALL_INFO, -1, "tcp_mss must be positive\n");
    if ( packet_coalescing == 0 ) out.fatal(CALL_INFO, -1, "packet_coalescing must be positive\n");
    tcp_initial_window_bytes = parse_bytes(params.find<UnitAlgebra>("tcp_initial_window_size", "4140B"));
    tcp_initial_ssthresh_bytes = parse_bytes(params.find<UnitAlgebra>("tcp_initial_slow_start_threshold", "41400B"));
    tcp_max_window_bytes = parse_bytes(params.find<UnitAlgebra>("tcp_max_window_size", "1073741824B"));
    tcp_loss_window_bytes = parse_bytes(params.find<UnitAlgebra>("tcp_loss_window_size", "1380B"));
    tcp_rto_ps = static_cast<SimTime_t>(params.find<uint64_t>("tcp_rto_ns", 1000000)) * 1000ULL;
    tcp_minimum_rto_ps = static_cast<SimTime_t>(params.find<uint64_t>("tcp_minimum_rto_ns", 1000000)) * 1000ULL;
    tcp_clock_on_enqueue = params.find<bool>("tcp_clock_on_enqueue", "false");
    dctcp_weight_new = params.find<double>("dctcp_weight_new_estimation", 0.0625);
    if ( dctcp_weight_new < 0.0 || dctcp_weight_new > 1.0 ) {
        out.fatal(CALL_INFO, -1, "dctcp_weight_new_estimation must be between 0 and 1\n");
    }
    dctcp_weight_old = 1.0 - dctcp_weight_new;
    tcp_mss_bytes_squared = static_cast<double>(tcp_mss_bytes) * static_cast<double>(tcp_mss_bytes);
    tcp_retransmits_stat = registerStatistic<uint64_t>("tcp_retransmits");

    flow_stats_path = params.find<std::string>("flow_stats", "");
    flow_stats_writer_id = params.find<int>("flow_stats_writer_id", 0);
    debug_endpoint_id = params.find<int>("debug_endpoint_id", -1);
    end_when_all_flows_complete = params.find<bool>("end_when_all_flows_complete", "false");
    if ( id == flow_stats_writer_id ) {
        std::lock_guard<std::mutex> lock(g_completion_mutex);
        g_flow_finish_ps.clear();
        g_flow_received_packets.clear();
        g_expected_flow_count = 0;
        g_all_flows_complete = false;
    }

    link_if = loadUserSubComponent<SimpleNetwork>("networkIF", ComponentInfo::SHARE_NONE, 1);
    if ( !link_if ) {
        Params if_params;
        if_params.insert("link_bw", params.find<std::string>("link_bw"));
        if_params.insert("input_buf_size", params.find<std::string>("buffer_size", "8MB"));
        if_params.insert("output_buf_size", params.find<std::string>("buffer_size", "8MB"));
        if_params.insert("port_name", "rtr");
        link_if = loadAnonymousSubComponent<SimpleNetwork>(
            "merlin.linkcontrol", "networkIF", 0,
            ComponentInfo::SHARE_PORTS | ComponentInfo::INSERT_STATS,
            if_params, 1);
    }

    recv_notify_functor = new SimpleNetwork::Handler<SegmentedTraceEndpoint, &SegmentedTraceEndpoint::handle_receive>(this);
    send_notify_functor = new SimpleNetwork::Handler<SegmentedTraceEndpoint, &SegmentedTraceEndpoint::send_notify>(this);
    link_if->setNotifyOnReceive(recv_notify_functor);

    base_tc = registerTimeBase("1ps", false);
    timing_link = configureSelfLink("timing_link", base_tc,
        new Event::Handler<SegmentedTraceEndpoint, &SegmentedTraceEndpoint::fire>(this));
    end_link = configureSelfLink("end_link", base_tc,
        new Event::Handler<SegmentedTraceEndpoint, &SegmentedTraceEndpoint::end_sim>(this));

    UnitAlgebra drain_ua = params.find<UnitAlgebra>("drain_time", "10us");
    if ( !drain_ua.hasUnits("s") ) out.fatal(CALL_INFO, -1, "drain_time must have time units\n");
    drain_time_ps = (drain_ua / UnitAlgebra("1ps")).getRoundedValue();

    bool found_end_time = false;
    UnitAlgebra end_ua = params.find<UnitAlgebra>("end_time", found_end_time);
    if ( found_end_time ) {
        if ( !end_ua.hasUnits("s") ) out.fatal(CALL_INFO, -1, "end_time must have time units\n");
        end_time_ps = (end_ua / UnitAlgebra("1ps")).getRoundedValue();
        has_explicit_end_time = true;
    }

    registerAsPrimaryComponent();
    primaryComponentDoNotEndSim();

    std::string trace_file = params.find<std::string>("trace_file", "");
    if ( trace_file.empty() ) out.fatal(CALL_INFO, -1, "trace_file must be set\n");
    load_trace(trace_file);
    if ( id == flow_stats_writer_id ) {
        std::lock_guard<std::mutex> lock(g_completion_mutex);
        g_expected_flow_count = flows.size();
    }
    g_endpoints.push_back(this);
}

SegmentedTraceEndpoint::~SegmentedTraceEndpoint()
{
    g_endpoints.erase(
        std::remove(g_endpoints.begin(), g_endpoints.end(), this),
        g_endpoints.end());
}

void SegmentedTraceEndpoint::load_trace(const std::string& path)
{
    std::ifstream f(path);
    if ( !f.is_open() ) out.fatal(CALL_INFO, -1, "cannot open trace_file: %s\n", path.c_str());

    std::string line;
    int flow_id = 0;
    size_t lineno = 0;
    while ( std::getline(f, line) ) {
        ++lineno;
        if ( line.empty() || line[0] == '#' ) continue;
        if ( lineno == 1 && !std::isdigit(static_cast<unsigned char>(line[0])) ) continue;

        std::stringstream ss(line);
        std::string t_s, src_s, dst_s, size_s;
        if ( !std::getline(ss, t_s, ',') ) continue;
        if ( !std::getline(ss, src_s, ',') ) continue;
        if ( !std::getline(ss, dst_s, ',') ) continue;
        if ( !std::getline(ss, size_s, ',') ) continue;

        double time_ns = std::atof(t_s.c_str());
        int src = std::atoi(src_s.c_str());
        int dst = std::atoi(dst_s.c_str());
        uint64_t size_bytes = std::strtoull(size_s.c_str(), nullptr, 10);
        if ( src < 0 || src >= num_peers || dst < 0 || dst >= num_peers ) {
            out.fatal(CALL_INFO, -1, "trace line %zu endpoint out of range\n", lineno);
        }
        if ( size_bytes == 0 || src == dst ) {
            ++flow_id;
            continue;
        }

        bool is_local_source = src == id;
        bool is_local_destination = dst == id;
        bool keep_flow_meta = is_local_source || is_local_destination || id == flow_stats_writer_id;
        uint64_t data_packets = (size_bytes + tcp_mss_bytes - 1) / tcp_mss_bytes;
        uint64_t event_count = raw_event_size_bytes > 0
            ? (size_bytes + raw_event_size_bytes - 1) / raw_event_size_bytes
            : (data_packets + packet_coalescing - 1) / packet_coalescing;
        if ( event_count > std::numeric_limits<uint32_t>::max() ) {
            out.fatal(CALL_INFO, -1,
                      "trace line %zu flow requires %" PRIu64 " raw events; increase raw_event_size or packet_coalescing\n",
                      lineno, event_count);
        }
        uint32_t expected = static_cast<uint32_t>(event_count);
        FlowMeta meta;
        if ( keep_flow_meta ) {
            meta.src = src;
            meta.dst = dst;
            meta.size_bytes = size_bytes;
            meta.start_ps = static_cast<SimTime_t>(time_ns * 1000.0);
            meta.expected_packets = expected;
            flows.emplace(flow_id, meta);
        }

        if ( is_local_source ) {
            if ( transport_mode == TransportMode::Raw ) {
                for ( uint32_t seq = 0; seq < expected; ++seq ) {
                    uint64_t payload_bytes = 0;
                    uint64_t wire_bytes = 0;
                    if ( raw_event_size_bytes > 0 ) {
                        uint64_t data_offset = static_cast<uint64_t>(seq) * raw_event_size_bytes;
                        payload_bytes = std::min<uint64_t>(size_bytes - data_offset, raw_event_size_bytes);
                        wire_bytes = payload_bytes;
                    } else {
                        uint64_t packet_idx = static_cast<uint64_t>(seq) * packet_coalescing;
                        uint64_t packets_in_group = std::min<uint64_t>(
                            packet_coalescing, data_packets - packet_idx);
                        uint64_t data_offset = packet_idx * tcp_mss_bytes;
                        payload_bytes = std::min<uint64_t>(
                            size_bytes - data_offset, packets_in_group * tcp_mss_bytes);
                        wire_bytes = payload_bytes + packets_in_group * (tcp_header_bytes + ip_header_bytes);
                    }
                    PacketRow row;
                    row.time_ps = meta.start_ps;
                    row.dst = dst;
                    row.size_bits = wire_bytes * 8ULL;
                    row.flow_id = flow_id;
                    row.head = seq == 0;
                    row.tail = seq + 1 == expected;
                    rows.push_back(row);
                }
            } else {
                local_flow_start_order.push_back(flow_id);
            }
        }
        ++flow_id;
    }

    std::stable_sort(rows.begin(), rows.end(), [](const PacketRow& a, const PacketRow& b) {
        if ( a.time_ps != b.time_ps ) return a.time_ps < b.time_ps;
        if ( a.flow_id != b.flow_id ) return a.flow_id < b.flow_id;
        return a.tail < b.tail;
    });
    std::stable_sort(local_flow_start_order.begin(), local_flow_start_order.end(), [this](int a, int b) {
        const FlowMeta& left = flows.at(a);
        const FlowMeta& right = flows.at(b);
        if ( left.start_ps != right.start_ps ) return left.start_ps < right.start_ps;
        return a < b;
    });
}

void SegmentedTraceEndpoint::init(unsigned int phase) { link_if->init(phase); }

void SegmentedTraceEndpoint::setup()
{
    link_if->setup();
    SimTime_t last_ts = 0;
    for ( const auto& item : flows ) last_ts = std::max(last_ts, item.second.start_ps);
    SimTime_t stop_ts = has_explicit_end_time ? end_time_ps : (last_ts + drain_time_ps);
    end_link->send(stop_ts, nullptr);
    if ( id == debug_endpoint_id ) {
        out.output("debug setup rows=%zu first_time_ps=%" PRIu64 " stop_ps=%" PRIu64 "\n",
                   rows.size(),
                   rows.empty() ? 0 : rows[0].time_ps,
                   stop_ts);
        out.output("debug network_initialized=%d space_1b=%d\n",
                   link_if->isNetworkInitialized() ? 1 : 0,
                   link_if->spaceToSend(0, 1) ? 1 : 0);
    }
    if ( transport_mode == TransportMode::Raw ) {
        if ( !rows.empty() ) timing_link->send(std::max<SimTime_t>(1000, rows[0].time_ps), nullptr);
    } else if ( !local_flow_start_order.empty() ) {
        SimTime_t first = flows.at(local_flow_start_order[0]).start_ps;
        timing_link->send(std::max<SimTime_t>(1000, first), nullptr);
    }
}

void SegmentedTraceEndpoint::finish()
{
    link_if->finish();
    if ( id == flow_stats_writer_id && !flow_stats_path.empty() && !flow_stats_written ) {
        write_flow_stats();
        flow_stats_written = true;
    }
}

void SegmentedTraceEndpoint::fire(Event* /*ev*/)
{
    SimTime_t current_time = getCurrentSimTime(base_tc);
    if ( next_rto_wake_ps != 0 && current_time >= next_rto_wake_ps ) next_rto_wake_ps = 0;
    if ( transport_mode == TransportMode::Raw ) {
        progress_rows(current_time);
        if ( next_idx >= rows.size() ) return;
        if ( rows[next_idx].time_ps <= current_time ) link_if->setNotifyOnSend(send_notify_functor);
        else timing_link->send(rows[next_idx].time_ps - current_time, nullptr);
    } else {
        progress_tcp(current_time);
    }
}

void SegmentedTraceEndpoint::end_sim(Event* /*ev*/)
{
    reached_configured_end = true;
    primaryComponentOKToEndSim();
}

void SegmentedTraceEndpoint::release_after_global_completion()
{
    if ( early_completion_released ) return;
    reached_configured_end = true;
    if ( id == flow_stats_writer_id && !flow_stats_path.empty() && !flow_stats_written ) {
        write_flow_stats();
        flow_stats_written = true;
    }
    early_completion_released = true;
    primaryComponentOKToEndSim();
}

void SegmentedTraceEndpoint::maybe_end_when_all_flows_complete(SimTime_t /*current_time*/)
{
    if ( !end_when_all_flows_complete ) return;

    bool should_release = false;
    {
        std::lock_guard<std::mutex> lock(g_completion_mutex);
        if ( g_all_flows_complete ) {
            should_release = true;
        } else if ( g_expected_flow_count > 0 && g_flow_finish_ps.size() >= g_expected_flow_count ) {
            g_all_flows_complete = true;
            should_release = true;
        }
    }

    if ( should_release ) {
        for ( auto* endpoint : g_endpoints ) endpoint->release_after_global_completion();
    }
}

void SegmentedTraceEndpoint::record_flow_completion(int flow_id, SimTime_t finish_ps, uint32_t received_packets)
{
    {
        std::lock_guard<std::mutex> lock(g_completion_mutex);
        g_flow_finish_ps[flow_id] = finish_ps;
        g_flow_received_packets[flow_id] = received_packets;
    }
    maybe_end_when_all_flows_complete(finish_ps);
}

void SegmentedTraceEndpoint::progress_rows(SimTime_t current_time)
{
    while ( next_idx < rows.size() && rows[next_idx].time_ps <= current_time ) {
        const PacketRow& row = rows[next_idx];
        if ( !link_if->spaceToSend(0, row.size_bits) ) {
            if ( id == debug_endpoint_id ) {
                out.output("debug blocked time_ps=%" PRIu64 " idx=%zu size_bits=%" PRIu64 "\n",
                           current_time, next_idx, row.size_bits);
            }
            return;
        }
        auto* req = new SimpleNetwork::Request(row.dst, id, row.size_bits, row.head, row.tail);
        req->setTraceID(row.flow_id);
        link_if->send(req, 0);
        if ( id == debug_endpoint_id && n_sent < 5 ) {
            out.output("debug sent time_ps=%" PRIu64 " idx=%zu dst=%d size_bits=%" PRIu64 "\n",
                       current_time, next_idx, row.dst, row.size_bits);
        }
        ++n_sent;
        ++next_idx;
    }
}

void SegmentedTraceEndpoint::progress_tcp(SimTime_t current_time)
{
    while ( next_flow_start_idx < local_flow_start_order.size() ) {
        int flow_id = local_flow_start_order[next_flow_start_idx];
        const FlowMeta& meta = flows.at(flow_id);
        if ( meta.start_ps > current_time ) break;
        start_tcp_flow(flow_id);
        ++next_flow_start_idx;
    }
    check_retransmits(current_time);
    try_send_pending_packets(current_time);
    if ( !pending_packets.empty() ) {
        link_if->setNotifyOnSend(send_notify_functor);
        return;
    }
    SimTime_t next_wake = 0;
    if ( next_flow_start_idx < local_flow_start_order.size() ) {
        next_wake = flows.at(local_flow_start_order[next_flow_start_idx]).start_ps;
    }
    if ( tcp_rto_ps > 0 && !rto_queue.empty() ) {
        SimTime_t rto_due = rto_queue.top().due_ps;
        if ( next_wake == 0 || rto_due < next_wake ) next_wake = rto_due;
    }
    if ( next_wake != 0 ) {
        if ( next_wake <= current_time ) link_if->setNotifyOnSend(send_notify_functor);
        else timing_link->send(next_wake - current_time, nullptr);
    }
}

void SegmentedTraceEndpoint::check_retransmits(SimTime_t current_time)
{
    if ( tcp_rto_ps == 0 ) return;
    while ( !rto_queue.empty() && rto_queue.top().due_ps <= current_time ) {
        RtoEntry entry = rto_queue.top();
        rto_queue.pop();

        if ( entry.kind == RtoKind::Syn ) {
            auto found = senders.find(entry.flow_id);
            if ( found == senders.end() ) continue;
            SenderState& sender = found->second;
            if ( sender.complete || !sender.syn_outstanding ||
                 sender.syn_send_time_ps != entry.send_time_ps ) {
                continue;
            }
            const FlowMeta& meta = flows.at(entry.flow_id);
            enqueue_tcp_packet(meta.dst, entry.flow_id, TcpKind::Syn, 0, 0, 0);
            sender.syn_send_time_ps = 0;
            ++n_retransmits;
            tcp_retransmits_stat->addData(1);
            halve_congestion_window(sender);
            continue;
        }

        if ( entry.kind == RtoKind::SynAck ) {
            auto found = receivers.find(entry.flow_id);
            if ( found == receivers.end() ) continue;
            ReceiverState& receiver = found->second;
            if ( !receiver.syn_ack_outstanding ||
                 receiver.syn_ack_send_time_ps != entry.send_time_ps ) {
                continue;
            }
            const FlowMeta& meta = flows.at(entry.flow_id);
            enqueue_tcp_packet(meta.src, entry.flow_id, TcpKind::SynAck, 0, receiver.receive_next, 0);
            receiver.syn_ack_send_time_ps = 0;
            ++n_retransmits;
            tcp_retransmits_stat->addData(1);
            continue;
        }

        auto found = senders.find(entry.flow_id);
        if ( found == senders.end() ) continue;
        SenderState& sender = found->second;
        if ( sender.complete ) continue;
        auto seg_it = std::find_if(
            sender.outstanding.begin(),
            sender.outstanding.end(),
            [&entry](const OutstandingSeg& seg) {
                return seg.seq == entry.seq && seg.send_time_ps == entry.send_time_ps;
            });
        if ( seg_it == sender.outstanding.end() ) continue;

        const FlowMeta& meta = flows.at(entry.flow_id);
        uint64_t size = flow_segment_size(meta, seg_it->seq);
        if ( size == 0 ) continue;
        enqueue_tcp_packet(meta.dst, entry.flow_id, TcpKind::Data, seg_it->seq, 0, size);
        seg_it->send_time_ps = 0;
        ++seg_it->retx_count;
        ++n_retransmits;
        tcp_retransmits_stat->addData(1);
        halve_congestion_window(sender);
    }
}

void SegmentedTraceEndpoint::halve_congestion_window(SenderState& sender)
{
    sender.congestion_window = std::min(
        std::max(static_cast<double>(tcp_loss_window_bytes), sender.congestion_window / 2.0),
        static_cast<double>(tcp_max_window_bytes));
    sender.slow_start_threshold = sender.congestion_window;
}

void SegmentedTraceEndpoint::schedule_next_rto_check(SimTime_t current_time)
{
    if ( tcp_rto_ps == 0 ) return;
    if ( rto_queue.empty() ) return;

    SimTime_t next_wake = rto_queue.top().due_ps;
    if ( next_rto_wake_ps != 0 && next_rto_wake_ps <= next_wake ) return;
    next_rto_wake_ps = next_wake;
    timing_link->send(next_wake > current_time ? next_wake - current_time : 1, nullptr);
}

void SegmentedTraceEndpoint::schedule_rto_entry(
    int flow_id,
    RtoKind kind,
    uint64_t seq,
    SimTime_t send_time_ps,
    SimTime_t timeout_ps)
{
    if ( tcp_rto_ps == 0 || timeout_ps == 0 ) return;

    RtoEntry entry;
    entry.due_ps = send_time_ps + timeout_ps;
    entry.flow_id = flow_id;
    entry.kind = kind;
    entry.seq = seq;
    entry.send_time_ps = send_time_ps;
    rto_queue.push(entry);
}

void SegmentedTraceEndpoint::start_tcp_flow(int flow_id)
{
    FlowMeta& meta = flows.at(flow_id);
    SenderState sender;
    sender.started = true;
    sender.syn_outstanding = true;
    sender.syn_send_time_ps = 0;
    sender.round_trip_timeout_ps = tcp_rto_ps;
    sender.send_unack = 0;
    sender.send_next = 1;
    sender.congestion_window = static_cast<double>(tcp_initial_window_bytes);
    sender.slow_start_threshold = static_cast<double>(tcp_initial_ssthresh_bytes);
    senders[flow_id] = sender;
    enqueue_tcp_packet(meta.dst, flow_id, TcpKind::Syn, 0, 0, 0);
}

void SegmentedTraceEndpoint::enqueue_tcp_packet(
    int dst,
    int flow_id,
    TcpKind kind,
    uint64_t seq,
    uint64_t ack,
    uint64_t data_bytes,
    bool ece,
    const std::vector<AckRange>& selective_ack_ranges)
{
    PendingPacket packet;
    packet.dst = dst;
    packet.flow_id = flow_id;
    packet.kind = kind;
    packet.seq = seq;
    packet.ack = ack;
    packet.data_bytes = data_bytes;
    packet.departure_time_ps = getCurrentSimTime(base_tc);
    packet.ece = ece;
    packet.selective_ack_ranges = selective_ack_ranges;
    packet.size_bits = (data_bytes + tcp_header_bytes + ip_header_bytes) * 8ULL;
    packet.head = kind == TcpKind::Syn;
    packet.tail = false;
    pending_packets.push_back(packet);
}

uint64_t SegmentedTraceEndpoint::flow_segment_size(const FlowMeta& meta, uint64_t seq) const
{
    if ( seq == 0 || seq > meta.size_bytes ) return 0;
    return std::min<uint64_t>(tcp_mss_bytes, meta.size_bytes - seq + 1);
}

void SegmentedTraceEndpoint::send_pending_data(int flow_id)
{
    FlowMeta& meta = flows.at(flow_id);
    SenderState& sender = senders.at(flow_id);
    uint64_t window = static_cast<uint64_t>(std::min(sender.congestion_window, static_cast<double>(tcp_max_window_bytes)));
    uint64_t last_unack = sender.send_unack + window;
    SimTime_t now = getCurrentSimTime(base_tc);
    while ( sender.send_next <= last_unack ) {
        uint64_t amount = flow_segment_size(meta, sender.send_next);
        if ( amount == 0 || last_unack - sender.send_next < amount ) break;
        if ( sender.acknowledged_seg_start_seq_numbers.count(sender.send_next) != 0 ) {
            sender.send_next += amount;
            continue;
        }
        uint64_t seq = sender.send_next;
        OutstandingSeg seg;
        seg.seq = seq;
        seg.send_time_ps = 0;
        sender.outstanding.push_back(seg);
        sender.send_next += amount;
        enqueue_tcp_packet(meta.dst, flow_id, TcpKind::Data, seq, 0, amount);
    }
    schedule_next_rto_check(now);
}

void SegmentedTraceEndpoint::handle_tcp_packet(int flow_id, const TcpPayload& packet)
{
    FlowMeta& meta = flows.at(flow_id);
    if ( packet.kind == TcpKind::Syn ) {
        ReceiverState receiver;
        receiver.receive_next = packet.seq + 1;
        receiver.send_next = 1;
        receiver.established = false;
        receiver.syn_ack_outstanding = true;
        receiver.syn_ack_send_time_ps = 0;
        receivers[flow_id] = receiver;
        enqueue_tcp_packet(meta.src, flow_id, TcpKind::SynAck, 0, receiver.receive_next, 0);
        return;
    }

    if ( packet.kind == TcpKind::SynAck ) {
        auto found = senders.find(flow_id);
        if ( found == senders.end() || found->second.complete ) return;
        SenderState& sender = found->second;
        if ( sender.established ) {
            enqueue_tcp_packet(meta.dst, flow_id, TcpKind::Ack, sender.send_next, packet.seq + 1, 0, packet.ecn);
            pending_packets.back().echo_departure_time_ps = packet.departure_time_ps;
            return;
        }
        sender.established = true;
        sender.syn_outstanding = false;
        sender.send_unack = packet.ack;
        enqueue_tcp_packet(meta.dst, flow_id, TcpKind::Ack, sender.send_next, packet.seq + 1, 0);
        send_pending_data(flow_id);
        return;
    }

    if ( packet.kind == TcpKind::Ack ) {
        auto receiver_found = receivers.find(flow_id);
        if ( receiver_found != receivers.end() ) {
            ReceiverState& receiver = receiver_found->second;
            if ( !receiver.established && packet.ack == receiver.send_next ) {
                receiver.established = true;
                receiver.syn_ack_outstanding = false;
            }
            return;
        }
        handle_tcp_ack(flow_id, packet);
        return;
    }

    if ( packet.kind == TcpKind::Data ) {
        ReceiverState& receiver = receivers[flow_id];
        if ( packet.seq == receiver.receive_next ) {
            advance_receive_next(receiver, packet.seq + packet.data_bytes);
        } else if ( packet.seq > receiver.receive_next ) {
            add_selective_ack_range(receiver, packet.seq, packet.seq + packet.data_bytes);
        }
        enqueue_tcp_packet(
            meta.src,
            flow_id,
            TcpKind::Ack,
            receiver.send_next,
            receiver.receive_next,
            0,
            packet.ecn,
            receiver.selective_ack_ranges);
        pending_packets.back().echo_departure_time_ps = packet.departure_time_ps;
    }
}

void SegmentedTraceEndpoint::handle_tcp_ack(int flow_id, const TcpPayload& packet)
{
    auto found = senders.find(flow_id);
    if ( found == senders.end() || found->second.complete ) return;
    FlowMeta& meta = flows.at(flow_id);
    SenderState& sender = found->second;
    uint64_t ack = packet.ack;
    bool ece = packet.ece;
    int new_packets_acked = 0;
    uint64_t acknowledged_bytes = 0;
    update_round_trip_timeout(sender, packet.echo_departure_time_ps);

    std::vector<uint64_t> outstanding_seqs;
    outstanding_seqs.reserve(sender.outstanding.size());
    for ( const auto& seg : sender.outstanding ) outstanding_seqs.push_back(seg.seq);

    for ( uint64_t seq : outstanding_seqs ) {
        uint64_t size = flow_segment_size(meta, seq);
        if ( size == 0 ) continue;
        uint64_t seg_ack = seq + size;
        size_t sack_count = std::min(packet.sack_low.size(), packet.sack_high.size());
        for ( size_t i = 0; i < sack_count; ++i ) {
            if ( seq >= packet.sack_low[i] && seg_ack <= packet.sack_high[i] ) {
                if ( confirm_segment(sender, seq) ) ++new_packets_acked;
                break;
            }
        }
    }

    outstanding_seqs.clear();
    outstanding_seqs.reserve(sender.outstanding.size());
    for ( const auto& seg : sender.outstanding ) outstanding_seqs.push_back(seg.seq);

    for ( uint64_t seq : outstanding_seqs ) {
        uint64_t size = flow_segment_size(meta, seq);
        if ( size > 0 && seq + size <= ack ) {
            if ( confirm_segment(sender, seq) ) ++new_packets_acked;
        }
    }

    while ( sender.acknowledged_seg_start_seq_numbers.count(sender.send_unack) != 0 ) {
        sender.acknowledged_seg_start_seq_numbers.erase(sender.send_unack);
        uint64_t size = flow_segment_size(meta, sender.send_unack);
        if ( size == 0 ) break;
        sender.send_unack += size;
        acknowledged_bytes += size;
    }
    if ( sender.send_next < sender.send_unack ) sender.send_next = sender.send_unack;
    if ( ece ) {
        sender.congestion_window = std::max(
            static_cast<double>(tcp_loss_window_bytes),
            (1.0 - sender.dctcp_alpha_fraction / 2.0) * sender.congestion_window);
        sender.slow_start_threshold = sender.congestion_window;
    }
    for ( int i = 0; i < new_packets_acked; ++i ) {
        if ( sender.congestion_window < sender.slow_start_threshold ) {
            sender.congestion_window += static_cast<double>(tcp_mss_bytes);
        } else {
            sender.congestion_window += tcp_mss_bytes_squared / 2.0 / sender.congestion_window;
        }
    }
    update_dctcp_alpha(sender, acknowledged_bytes, ece);
    if ( acknowledged_bytes > 0 && sender.send_unack == meta.size_bytes + 1 ) {
        sender.complete = true;
        meta.finish_ps = getCurrentSimTime(base_tc);
        meta.received_packets = meta.expected_packets;
        record_flow_completion(flow_id, meta.finish_ps, meta.received_packets);
        return;
    }
    send_pending_data(flow_id);
}

void SegmentedTraceEndpoint::add_selective_ack_range(ReceiverState& receiver, uint64_t low, uint64_t high)
{
    if ( low >= high ) return;

    for ( const auto& range : receiver.selective_ack_ranges ) {
        if ( low >= range.low && high <= range.high ) return;
    }

    AckRange merged{low, high};
    std::vector<AckRange> ranges;
    ranges.reserve(receiver.selective_ack_ranges.size() + 1);
    bool inserted = false;
    for ( const auto& range : receiver.selective_ack_ranges ) {
        if ( range.high < merged.low ) {
            ranges.push_back(range);
        } else if ( merged.high < range.low ) {
            if ( !inserted ) {
                ranges.push_back(merged);
                inserted = true;
            }
            ranges.push_back(range);
        } else {
            merged.low = std::min(merged.low, range.low);
            merged.high = std::max(merged.high, range.high);
        }
    }
    if ( !inserted ) ranges.push_back(merged);
    receiver.selective_ack_ranges.swap(ranges);
}

void SegmentedTraceEndpoint::advance_receive_next(ReceiverState& receiver, uint64_t ack)
{
    receiver.receive_next = ack;
    bool advanced = true;
    while ( advanced ) {
        advanced = false;
        for ( auto it = receiver.selective_ack_ranges.begin(); it != receiver.selective_ack_ranges.end(); ++it ) {
            if ( it->low == receiver.receive_next ) {
                receiver.receive_next = it->high;
                receiver.selective_ack_ranges.erase(it);
                advanced = true;
                break;
            }
        }
    }
}

bool SegmentedTraceEndpoint::confirm_segment(SenderState& sender, uint64_t seq)
{
    auto it = std::find_if(
        sender.outstanding.begin(),
        sender.outstanding.end(),
        [seq](const OutstandingSeg& seg) { return seg.seq == seq; });
    if ( it == sender.outstanding.end() ) return false;
    sender.outstanding.erase(it);
    sender.acknowledged_seg_start_seq_numbers.insert(seq);
    return true;
}

void SegmentedTraceEndpoint::update_round_trip_timeout(SenderState& sender, SimTime_t echo_departure_time_ps)
{
    if ( echo_departure_time_ps == 0 ) return;
    SimTime_t now = getCurrentSimTime(base_tc);
    if ( now < echo_departure_time_ps ) return;

    double rtt_ps = static_cast<double>(now - echo_departure_time_ps);
    if ( sender.first_rtt_measurement ) {
        sender.smooth_rtt_ps = rtt_ps;
        sender.rtt_variation_ps = sender.smooth_rtt_ps / 2.0;
        sender.first_rtt_measurement = false;
    } else {
        sender.rtt_variation_ps =
            0.75 * sender.rtt_variation_ps +
            0.25 * std::fabs(sender.smooth_rtt_ps - rtt_ps);
        sender.smooth_rtt_ps = 0.875 * sender.smooth_rtt_ps + 0.125 * rtt_ps;
    }
    double rto_ps = 2.0 * sender.smooth_rtt_ps + 4.0 * sender.rtt_variation_ps;
    sender.round_trip_timeout_ps = std::max(
        tcp_minimum_rto_ps,
        static_cast<SimTime_t>(std::ceil(rto_ps)));
}

void SegmentedTraceEndpoint::update_dctcp_alpha(SenderState& sender, uint64_t acknowledged_bytes, bool ece)
{
    sender.dctcp_total_bytes += acknowledged_bytes;
    if ( ece ) sender.dctcp_marked_bytes += acknowledged_bytes;
    if ( sender.dctcp_total_bytes < sender.dctcp_alpha_update_window ) return;

    if ( sender.dctcp_total_bytes > 0 ) {
        sender.dctcp_alpha_fraction =
            dctcp_weight_old * sender.dctcp_alpha_fraction +
            dctcp_weight_new *
                (static_cast<double>(sender.dctcp_marked_bytes) /
                 static_cast<double>(sender.dctcp_total_bytes));
    } else {
        sender.dctcp_alpha_fraction = 0.0;
    }
    sender.dctcp_marked_bytes = 0;
    sender.dctcp_total_bytes = 0;
    sender.dctcp_alpha_update_window = static_cast<uint64_t>(sender.congestion_window);
}

bool SegmentedTraceEndpoint::mark_tcp_packet_sent(const PendingPacket& packet, SimTime_t current_time)
{
    SimTime_t clock_time = tcp_clock_on_enqueue ? packet.departure_time_ps : current_time;

    if ( packet.kind == TcpKind::Ack ) return true;

    if ( packet.kind == TcpKind::Syn ) {
        auto found = senders.find(packet.flow_id);
        if ( found == senders.end() ) return false;
        SenderState& sender = found->second;
        if ( sender.complete || !sender.syn_outstanding ) return false;
        sender.syn_send_time_ps = clock_time;
        schedule_rto_entry(
            packet.flow_id,
            RtoKind::Syn,
            0,
            sender.syn_send_time_ps,
            sender.round_trip_timeout_ps);
        return true;
    }

    if ( packet.kind == TcpKind::SynAck ) {
        auto found = receivers.find(packet.flow_id);
        if ( found == receivers.end() ) return false;
        ReceiverState& receiver = found->second;
        if ( !receiver.syn_ack_outstanding ) return false;
        receiver.syn_ack_send_time_ps = clock_time;
        schedule_rto_entry(
            packet.flow_id,
            RtoKind::SynAck,
            0,
            receiver.syn_ack_send_time_ps,
            tcp_rto_ps);
        return true;
    }

    auto found = senders.find(packet.flow_id);
    if ( found == senders.end() ) return false;
    SenderState& sender = found->second;
    if ( sender.complete ) return false;
    auto seg_it = std::find_if(
        sender.outstanding.begin(),
        sender.outstanding.end(),
        [&packet](const OutstandingSeg& seg) { return seg.seq == packet.seq; });
    if ( seg_it == sender.outstanding.end() ) return false;
    seg_it->send_time_ps = clock_time;
    schedule_rto_entry(
        packet.flow_id,
        RtoKind::Data,
        seg_it->seq,
        seg_it->send_time_ps,
        sender.round_trip_timeout_ps);
    return true;
}

void SegmentedTraceEndpoint::try_send_pending_packets(SimTime_t current_time)
{
    bool sent_any = false;
    while ( !pending_packets.empty() ) {
        const PendingPacket& packet = pending_packets.front();
        if ( !link_if->spaceToSend(0, packet.size_bits) ) return;
        if ( !mark_tcp_packet_sent(packet, current_time) ) {
            pending_packets.pop_front();
            continue;
        }
        auto* payload = new TcpPayload(packet.kind, packet.seq, packet.ack, packet.data_bytes, packet.ece);
        payload->departure_time_ps = tcp_clock_on_enqueue ? packet.departure_time_ps : current_time;
        payload->echo_departure_time_ps = packet.echo_departure_time_ps;
        payload->sack_low.reserve(packet.selective_ack_ranges.size());
        payload->sack_high.reserve(packet.selective_ack_ranges.size());
        for ( const auto& range : packet.selective_ack_ranges ) {
            payload->sack_low.push_back(range.low);
            payload->sack_high.push_back(range.high);
        }
        auto* req = new SimpleNetwork::Request(packet.dst, id, packet.size_bits, packet.head, packet.tail, payload);
        req->setTraceID(packet.flow_id);
        link_if->send(req, 0);
        if ( id == debug_endpoint_id && n_sent < 5 ) {
            out.output("debug tcp sent time_ps=%" PRIu64 " flow=%d dst=%d size_bits=%" PRIu64 " kind=%d seq=%" PRIu64 " ack=%" PRIu64 "\n",
                       current_time, packet.flow_id, packet.dst, packet.size_bits,
                       static_cast<int>(packet.kind), packet.seq, packet.ack);
        }
        ++n_sent;
        sent_any = true;
        pending_packets.pop_front();
    }
    if ( sent_any && transport_mode == TransportMode::SimpleTcp ) schedule_next_rto_check(current_time);
}

bool SegmentedTraceEndpoint::send_notify(int /*vn*/)
{
    SimTime_t current_time = getCurrentSimTime(base_tc);
    if ( transport_mode == TransportMode::Raw ) {
        progress_rows(current_time);
        if ( next_idx >= rows.size() ) return false;
        if ( rows[next_idx].time_ps <= current_time ) return true;
        timing_link->send(rows[next_idx].time_ps - current_time, nullptr);
        return false;
    }
    progress_tcp(current_time);
    return !pending_packets.empty();
}

bool SegmentedTraceEndpoint::handle_receive(int vn)
{
    bool keep_armed = false;
    while ( SimpleNetwork::Request* req = link_if->recv(vn) ) {
        ++n_recv;
        int flow_id = req->getTraceID();
        if ( transport_mode == TransportMode::Raw ) {
            auto found = flows.find(flow_id);
            if ( found != flows.end() ) {
                FlowMeta& meta = found->second;
                meta.received_packets++;
                if ( meta.received_packets == meta.expected_packets ) {
                    meta.finish_ps = getCurrentSimTime(base_tc);
                    record_flow_completion(flow_id, meta.finish_ps, meta.received_packets);
                }
            }
        } else if ( auto* ev = req->takePayload() ) {
            auto* packet = dynamic_cast<TcpPayload*>(ev);
            if ( packet ) {
                // ECN marks come from SimpleNetwork::Request::getCongestionEncountered(), which needs the
                // group's modified SST core; official SST 16.0.0 has no such call, so simple_tcp runs without
                // ECN marks here (raw mode is unaffected).
                handle_tcp_packet(flow_id, *packet);
            }
            delete ev;
        }
        delete req;
        keep_armed = true;
    }
    if ( transport_mode == TransportMode::SimpleTcp ) {
        try_send_pending_packets(getCurrentSimTime(base_tc));
        if ( !pending_packets.empty() ) link_if->setNotifyOnSend(send_notify_functor);
    }
    return keep_armed;
}

void SegmentedTraceEndpoint::write_flow_stats() const
{
    std::lock_guard<std::mutex> lock(g_completion_mutex);
    std::ofstream out_file(flow_stats_path);
    out_file << "flow_id,src,dst,size_bytes,start_ns,finish_ns,fct_ns,received_packets,expected_packets,complete\n";
    std::vector<int> ids;
    ids.reserve(flows.size());
    for ( const auto& item : flows ) ids.push_back(item.first);
    std::sort(ids.begin(), ids.end());
    for ( int flow_id : ids ) {
        const FlowMeta& meta = flows.at(flow_id);
        auto global_finish = g_flow_finish_ps.find(flow_id);
        uint32_t received_packets = meta.received_packets;
        SST::SimTime_t finish_ps = meta.finish_ps;
        if ( global_finish != g_flow_finish_ps.end() ) {
            finish_ps = global_finish->second;
            received_packets = g_flow_received_packets.at(flow_id);
        }
        bool complete = meta.expected_packets > 0 && received_packets == meta.expected_packets;
        double start_ns = static_cast<double>(meta.start_ps) / 1000.0;
        double finish_ns = complete ? static_cast<double>(finish_ps) / 1000.0 : 0.0;
        double fct_ns = complete ? (finish_ns - start_ns) : 0.0;
        out_file << flow_id << ','
                 << meta.src << ','
                 << meta.dst << ','
                 << meta.size_bytes << ','
                 << start_ns << ','
                 << finish_ns << ','
                 << fct_ns << ','
                 << received_packets << ','
                 << meta.expected_packets << ','
                 << (complete ? 1 : 0) << '\n';
    }
}
