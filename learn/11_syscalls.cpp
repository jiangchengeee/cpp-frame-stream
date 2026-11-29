// 实验 11：看程序到底调用了哪些系统调用（用 strace 观察）
#include <fcntl.h>
#include <unistd.h>
#include <cstdio>
#include <thread>
#include <vector>

int main() {
    int fd = ::open("/tmp/strace_demo.txt", O_CREAT | O_WRONLY | O_TRUNC, 0644);
    ::write(fd, "hello syscalls\n", 15);
    ::fsync(fd);
    ::close(fd);

    std::vector<std::thread> ts;
    for (int i = 0; i < 3; ++i) ts.emplace_back([] { std::this_thread::sleep_for(std::chrono::milliseconds(10)); });
    for (auto& t : ts) t.join();
    std::puts("done");
    return 0;
}
