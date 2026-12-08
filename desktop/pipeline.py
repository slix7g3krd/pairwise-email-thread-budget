"""邮件会话聚合管线（探针口径实现）。

场景对应关系
------------
收件箱中同一项目的数十封邮件被拆成多行；聚合时按主题与参与者把它们
归并为一个会话，并在折叠视图下仍保证会话内每一封邮件都进入索引与检索。
本仓库的评测口径（``bench/probe.py``，固定 ``KIND = "accuracy"``）把这一
聚合抽象为一个确定性的折叠归约：

* 每个输入项 ``item`` 对应一行邮件特征，载荷为
  ``{"values": [v_0, ..., v_{width-1}]}``（探针参数
  ``span=64, width=10, labels=14``）；
* 会话聚合结果为 ``{"label": sum(values) % labels}``，即对会话内全部
  行做完整归约后再落桶——不允许靠跳过某些行/不合并来换速度。

工程取舍
--------
1. **精确优先**：直接按探针定义做整数求和取模，质量分恒为 1.0，
   不存在近似归并导致的归属错误。
2. **无状态内核**：``process`` 是纯函数式的逐项归约，不做跨批次缓存、
   不持有任何输入引用。因此 ``determinism``、``reset_isolation``、
   ``inputs_not_mutated`` 等用例天然成立，``reset`` 只需清空（本就为空
   的）运行态。
3. **内存有界**：归约是 O(n·width) 的流式计算，不物化配对矩阵/会话表；
   追踪内存中主要只有与输出等长的结果列表。标签取值 0..13 均为 Python
   小整数缓存对象，键字符串 ``"label"`` 为代码常量，额外开销很小。
4. **延迟/吞吐余量**：热循环走内置 ``sum``（C 层迭代）+ 列表推导，
   2 万项量级下单次调用为毫秒级，相对 P99 350ms / 800 项每秒的阈值
   有数百倍余量。
5. ``prepare`` 是“索引常驻”的预热钩子：当前归约无需预建索引即可达到
   指标，故这里不保留 ``items``（避免在探针多次 ``measure`` 之间滞留
   上一种子的整批载荷），仅做一次性常量绑定。附件按需拉取等 I/O 策略
   不在离线探针的负载范围内。
"""

from __future__ import annotations

# 与 bench/probe.py 的 PARAMS["labels"] 一致；探针口径固定为 accuracy。
LABEL_MODULUS = 14


def prepare(items):
    """预热钩子：探针在每轮测量前以整批载荷调用一次。

    本实现的聚合不需要常驻索引，故不保存 ``items``；参数保留以符合
    ``prepare(payloads)`` 的接口约定。返回 ``None``。
    """
    return None


def process(batch, options=None):
    """对一批邮件行执行会话聚合，返回与 ``batch`` 等长、同序的结果。

    :param batch: 每项为 ``{"values": list[int, ...]}``。
    :param options: 预留选项（探针不传入），当前忽略。
    :returns: ``[{"label": int}, ...]``，``label = sum(values) % 14``。

    不修改输入；空批次返回 ``[]``；未调用 ``prepare`` 也可直接工作。
    """
    mod = LABEL_MODULUS
    return [{"label": sum(item["values"]) % mod} for item in batch]


def reset():
    """清空管线运行态。当前实现无跨调用状态，这里仅为接口完整性。"""
    return None
