// 压测客户端：多线程灌帧，统计 QPS 与延迟分位
//
// 用法：./gen_frames [客户端数] [每个客户端帧数] [端口]
//   默认 4 个客户端、每个 20000 帧、端口 9999
//
// 每个客户端是"同步往返"模式：发一帧 → 等回包 → 记录这一次的往返耗时
// 这样测出来的 P50/P99 就是"一帧从发出到收到处理结果"的延迟
#include "buffer.h"
#include "frame_codec.h"

#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

using clk = std::chrono::steady_clock;

static double us_since(clk::time_point t0) {
    return std::chrono::duration<double, std::micro>(clk::now() - t0).count();
}

int main(int argc, char** argv) {
    const int clients = argc > 1 ? std::atoi(argv[1]) : 4;
    const int frames = argc > 2 ? std::atoi(argv[2]) : 20000;
    const int port = argc > 3 ? std::atoi(argv[3]) : 9999;

    std::atomic<long long> done{0};
    std::vector<double> latencies;              // 每帧往返耗时（微秒）
    std::mutex lat_mutex;
    std::atomic<int> failed{0};

    std::printf("压测：%d 个客户端 × %d 帧 = %d 帧，端口 %d\n", clients, frames, clients * frames, port);

    auto t_start = clk::now();
    std::vector<std::thread> threads;
    threads.reserve(clients);

    for (int c = 0; c < clients; ++c) {
        threads.emplace_back([&, c] {
            int fd = ::socket(AF_INET, SOCK_STREAM, 0);
            sockaddr_in addr{};
            addr.sin_family = AF_INET;
            addr.sin_addr.s_addr = inet_addr("127.0.0.1");
            addr.sin_port = htons((std::uint16_t)port);
            if (::connect(fd, (sockaddr*)&addr, sizeof(addr)) < 0) {
                ++failed;
                return;
            }
            int one = 1;
            setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));   // 关掉 Nagle，减少延迟

            Buffer in;
            std::vector<double> local;
            local.reserve(frames);

            for (int i = 0; i < frames; ++i) {
                std::string payload = "c" + std::to_string(c) + "-" + std::to_string(i);
                std::string frame = encode_frame(payload);

                auto t0 = clk::now();
                if (::write(fd, frame.data(), frame.size()) != (ssize_t)frame.size()) { ++failed; break; }

                // 等回包：循环读到至少一条完整帧
                std::vector<std::string> got;
                while (got.empty()) {
                    ssize_t n = in.read_fd(fd);
                    if (n <= 0) break;
                    got = decode_frames(in);
                }
                if (got.empty()) { ++failed; break; }

                local.push_back(us_since(t0));
                done.fetch_add(1, std::memory_order_relaxed);
            }
            ::close(fd);

            std::lock_guard<std::mutex> g(lat_mutex);
            latencies.insert(latencies.end(), local.begin(), local.end());
        });
    }
    for (auto& t : threads) t.join();

    double elapsed_s = us_since(t_start) / 1e6;

    if (latencies.empty()) {
        std::puts("没有成功的请求");
        return 1;
    }

    std::sort(latencies.begin(), latencies.end());
    auto pct = [&](double p) {
        std::size_t idx = (std::size_t)((latencies.size() - 1) * p / 100.0);
        return latencies[idx];
    };

    std::printf("\n========== 结果 ==========\n");
    std::printf("成功帧数      : %lld\n", (long long)latencies.size());
    std::printf("失败数        : %d\n", failed.load());
    std::printf("总耗时        : %.2f 秒\n", elapsed_s);
    std::printf("吞吐 QPS      : %.0f 帧/秒\n", latencies.size() / elapsed_s);
    std::printf("平均延迟      : %.1f µs\n", [&] {
        double s = 0;
        for (double v : latencies) s += v;
        return s / latencies.size();
    }());
    std::printf("P50 延迟      : %.1f µs\n", pct(50));
    std::printf("P99 延迟      : %.1f µs\n", pct(99));
    std::printf("最大延迟      : %.1f µs\n", latencies.back());
    return 0;
}
