// 实验 10：一个"有 bug 的程序"，用来练 gdb
// 跑法（直接运行会崩溃）：./dev.sh "make learn-10"
#include <cstdio>
#include <cstring>
#include <vector>

struct Node {
    int id;
    Node* next;
};

// 深层调用：main -> parse -> decode -> read_field
static int read_field(Node* n) {
    return n->id;                 // ← 如果 n 是空指针，这里就崩
}

static int decode(Node* n) {
    int v = read_field(n);        // 没检查 n 是否为空
    return v * 2;
}

static int parse(const char* input) {
    Node* head = nullptr;
    if (std::strcmp(input, "empty") != 0) {
        static Node real{42, nullptr};
        head = &real;
    }
    return decode(head);          // head 可能是 nullptr
}

int main() {
    std::printf("case 1: %d\n", parse("42"));
    std::printf("case 2 即将崩溃...\n");
    std::fflush(stdout);
    std::printf("case 2: %d\n", parse("empty"));
    return 0;
}
