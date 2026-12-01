# -*- coding: utf-8 -*-
"""
训练一个两层 MLP，把 8 维"传感器读数"分成 3 类：idle / moving / impact

模型结构：
    输入 8 维  --W1,b1-->  16 维  --ReLU-->  16 维  --W2,b2-->  3 维  --softmax--> 概率

导出文件 infer/model.txt，供 C++ 侧自己实现前向传播时读取。

跑法：./dev.sh "cd infer && python3 train.py"
"""

import numpy as np

# ============ 超参数 ============
N_TRAIN = 8000        # 训练样本数
N_TEST = 2000         # 测试样本数
HIDDEN = 16           # 隐藏层宽度
LR = 0.5              # 学习率（每次往"误差变小"的方向挪多远）
EPOCHS = 30           # 把训练数据看多少遍
BATCH = 128           # 每次用多少个样本估一次梯度

np.random.seed(42)


# ============ 1. 造数据 ============
def make_dataset(n):
    """
    造三类"传感器数据"。用不同的分布让它们可区分：

      idle  : 8 个读数都很小、接近 0          （静止）
      moving: 8 个读数整体偏大、有固定方向     （运动，读数整体抬升）
      impact: 只有一个读数突然很大            （撞击，尖峰）

    返回 X: (n, 8)、y: (n,) 其中 y ∈ {0,1,2}
    """
    X = np.zeros((n, 8))
    y = np.zeros(n, dtype=np.int64)

    for i in range(n):
        c = i % 3
        y[i] = c
        if c == 0:                                  # idle：小幅噪声
            X[i] = np.random.randn(8) * 0.3
        elif c == 1:                                # moving：整体 +1.5 左右
            X[i] = np.random.randn(8) * 0.5 + 1.5
        else:                                       # impact：随机一路出现大尖峰
            v = np.random.randn(8) * 0.3
            v[np.random.randint(8)] = 5.0 + np.random.randn() * 0.5
            X[i] = v

    # 打乱顺序，让每个 batch 里都有三类样本
    idx = np.random.permutation(n)
    return X[idx], y[idx]


# ============ 2. 模型：前向 + 反向 ============
def forward(X, W1, b1, W2, b2):
    """
    前向传播。每一行都是一次"矩阵乘 + 加偏置"，本质是**加权求和**：

        z1 = X·W1 + b1        输入 8 维 变成了 16 维（每个输出是 8 个输入的加权和）
        h  = ReLU(z1)         把负数压成 0（引入非线性，否则两层等于一层）
        z2 = h·W2 + b2        16 维 变成 3 维（每一类一个得分 logit）
        p  = softmax(z2)      把 3 个得分变成 3 个概率（指数后归一化，和为 1）
    """
    z1 = X @ W1 + b1          # (n,8)x(8,16) -> (n,16)
    h = np.maximum(0, z1)     # ReLU
    z2 = h @ W2 + b2          # (n,16)x(16,3) -> (n,3)
    # softmax：先减最大值再取指数，避免数值溢出（这一步很重要）
    z2_shift = z2 - z2.max(axis=1, keepdims=True)
    e = np.exp(z2_shift)
    p = e / e.sum(axis=1, keepdims=True)   # 每行加起来 = 1
    return z1, h, z2, p


def softmax_cross_entropy(p, y):
    """
    损失函数：交叉熵 = -log(正确类别的概率)。
    预测对 -> 概率接近 1 -> loss 接近 0；预测错 -> loss 很大。
    """
    n = p.shape[0]
    return -np.log(p[np.arange(n), y] + 1e-12).mean()


def backward(X, y, z1, h, p, W2):
    """
    反向传播：算出"每个参数该往哪个方向改，才能让 loss 变小"。

    这里只写结果，不推公式（推一遍要半页纸）。直觉：
      - dz2 = p - onehot(y)：正确类概率高就少改，低就多改
      - dW  = 上一层的输入转置 × 本层的误差
    """
    n = X.shape[0]
    onehot = np.zeros_like(p)
    onehot[np.arange(n), y] = 1.0

    dz2 = (p - onehot) / n            # (n,3)
    dW2 = h.T @ dz2                   # (16,3)
    db2 = dz2.sum(axis=0)             # (3,)

    dh = dz2 @ W2.T                   # (n,16) 误差回传到隐藏层
    dz1 = dh * (z1 > 0)               # ReLU 的导数：正数处为 1，负数处为 0
    dW1 = X.T @ dz1                   # (8,16)
    db1 = dz1.sum(axis=0)             # (16,)
    return dW1, db1, dW2, db2


# ============ 3. 训练 ============
def train():
    Xtr, ytr = make_dataset(N_TRAIN)
    Xte, yte = make_dataset(N_TEST)

    # 初始化：小随机数。全 0 会导致所有神经元同步更新（对称性问题）
    W1 = np.random.randn(8, HIDDEN) * 0.5
    b1 = np.zeros(HIDDEN)
    W2 = np.random.randn(HIDDEN, 3) * 0.5
    b2 = np.zeros(3)

    for epoch in range(EPOCHS):
        idx = np.random.permutation(N_TRAIN)
        Xtr, ytr = Xtr[idx], ytr[idx]

        for s in range(0, N_TRAIN, BATCH):
            xb = Xtr[s:s + BATCH]
            yb = ytr[s:s + BATCH]

            z1, h, z2, p = forward(xb, W1, b1, W2, b2)
            dW1, db1, dW2, db2 = backward(xb, yb, z1, h, p, W2)

            # 梯度下降：参数 -= 学习率 × 梯度（往 loss 变小的方向挪一小步）
            W1 -= LR * dW1
            b1 -= LR * db1
            W2 -= LR * dW2
            b2 -= LR * db2

        _, _, _, p_tr = forward(Xtr, W1, b1, W2, b2)
        _, _, _, p_te = forward(Xte, W1, b1, W2, b2)
        acc_tr = (p_tr.argmax(1) == ytr).mean()
        acc_te = (p_te.argmax(1) == yte).mean()
        loss = softmax_cross_entropy(p_tr, ytr)
        if epoch % 5 == 0 or epoch == EPOCHS - 1:
            print(f"epoch {epoch:3d}  loss={loss:.4f}  训练准确率={acc_tr:.3f}  测试准确率={acc_te:.3f}")

    return W1, b1, W2, b2, acc_te


# ============ 4. 导出权重（C++ 侧按这个格式读） ============
def export_model(path, W1, b1, W2, b2):
    def flat(a):
        return " ".join(f"{v:.9g}" for v in a.reshape(-1))

    with open(path, "w") as f:
        f.write("mlp-v1\n")                                  # 魔数
        f.write(f"{W1.shape[0]} {W1.shape[1]} {W2.shape[1]}\n")  # 8 16 3
        f.write("W1: " + flat(W1) + "\n")                    # 8×16，行优先
        f.write("b1: " + flat(b1) + "\n")                    # 16
        f.write("W2: " + flat(W2) + "\n")                    # 16×3，行优先
        f.write("b2: " + flat(b2) + "\n")                    # 3
    print(f"\n权重已导出 -> {path}")


if __name__ == "__main__":
    W1, b1, W2, b2, acc = train()

    # 挑几个样本，打印模型判断结果，方便和 C++ 侧对拍
    Xs, ys = make_dataset(5)
    _, _, _, p = forward(Xs, W1, b1, W2, b2)
    names = ["idle", "moving", "impact"]
    print("\n抽样验证（用第 1 条样本和 C++ 对拍）：")
    for i in range(5):
        pred = p[i].argmax()
        print(f"  样本{i}: 预测={names[pred]:6s} 置信={p[i][pred]:.3f}  真值={names[ys[i]]}")
        print(f"    输入 = [{', '.join(f'{v:.6g}' for v in Xs[i])}]")
        print(f"    概率 = [{', '.join(f'{v:.6f}' for v in p[i])}]")

    export_model("model.txt", W1, b1, W2, b2)
    print(f"\n最终测试准确率: {acc:.3f}")
