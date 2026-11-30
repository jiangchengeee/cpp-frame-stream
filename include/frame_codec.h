// 帧编解码：length-prefix 协议
//
// 帧格式（网络字节序/大端）：
//   +----------------+---------------------+
//   | 4 字节长度 N   |  N 字节 payload      |
//   +----------------+---------------------+
//
// 长度头只表示 payload 的字节数，不包含头本身。
#pragma once

#include "buffer.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

// 单帧 payload 的上限（16 MB）。超过视为协议错误，调用方应直接断开连接。
// 目的：防止异常/恶意的长度头导致缓冲区无限增长（内存炸弹）。
constexpr std::uint32_t kMaxFrameSize = 16u * 1024u * 1024u;

// 从 buf 中尽可能多地取出【完整帧】的 payload。
// - 每取出一条完整帧，就要把它从 buf 里消费掉（retrieve）
// - 如果剩余数据不足以构成一条完整帧（半包），必须原样保留在 buf 里，等下次数据到达
// - 返回值：本次取出的所有 payload（可能 0 条、1 条或多条）
// protocol_error：可选输出参数。若发现长度头超过 kMaxFrameSize，
// 会被置为 true（此时应断开连接，不要继续解析这个缓冲区）。
std::vector<std::string> decode_frames(Buffer& buf, bool* protocol_error = nullptr);

// 把一条 payload 编码成帧字节（4 字节长度头 + payload）
std::string encode_frame(const std::string& payload);
