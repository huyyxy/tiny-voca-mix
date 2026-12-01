# 双语文本清单

每行对应一句，供不同音色共用。共 31,799 条，其中中文 20,059 条、英文 8,750 条、中英混读 2,990 条。

| 训练集 | 验证集 | 测试集 |
| --- | --- | --- |
| [29,820 条](train.jsonl) | [979 条](validation.jsonl) | [1,000 条](test.jsonl) |

男声与女声合成时均沿用同一句的 `id` 和 `split`。本目录的纯中文记录仅提供标识和划分。[Colab 输入包](colab/tiny-voca-mix-colab-31799.zip) 包含三类文本的完整正文。

## 文本来源与使用条件

- 中文样本来自 tiny-voca-zh。现有来源说明未明确中文句子的再分发许可。[中文项目](https://github.com/xiaoliukuailiu/tiny-voca-zh)
- 英文句子来自 Muhammed Nazeem 的 tiny-voca dataset，覆盖两个批次。每条记录的 `text_source` 保留上游句子 ID、来源与许可标记。[上游数据集](https://huggingface.co/datasets/n4ze3m/tiny-voca) · [上游许可与第三方署名](https://huggingface.co/datasets/n4ze3m/tiny-voca/blob/main/LICENSE.md)
- 中英混读转写选自 Holy Lovenia 等人的 ASCEND，按 CC BY-SA 4.0 提供。本项目选取混读文本并为每句分配稳定 ID；每条转写的原始划分与记录编号见 `text_source.records`。[ASCEND 数据版本](https://huggingface.co/datasets/CAiRE/ASCEND/tree/b65b9bb) · [论文](https://aclanthology.org/2022.lrec-1.788/) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)

## Misaki 音素标注

[全量标注](phonemes/misaki.jsonl) 按本地完整文本清单的顺序逐行保存，使用 `id` 与上面的三个划分关联。每行包含项目音素字符串 `symbols`、对应的模型输入编号 `tokens`、逐音素重音 `stress` 以及生成前端的 `frontend` 指纹。拼音韵母的数字表示声调。安装项目的前端依赖后，在仓库根目录从输入包提取完整原文，再重新生成标注。

```sh
unzip -o dataset/colab/tiny-voca-mix-colab-31799.zip '*/inputs/corpus.jsonl' -d outputs
PYTHONPATH=src python scripts/annotate_corpus.py \
    outputs/tiny-voca-mix-qwen3-tts/inputs/corpus.jsonl dataset/phonemes/misaki.jsonl
```

配音笔记本使用 Qwen3-TTS 为男、女播音员分别合成全部 31,799 句。同一句的两段录音共享音素和重音。配对脚本按原句 ID 核对标注元数据与前端指纹，预处理再为每段录音单独计算音素时长。

当前训练输入包和训练笔记本已同步四轮 Misaki 纠错。31,799 条标注已全部重新生成，其中 5,694 条的模型输入音素编号有变化。在 Colab 使用同版训练笔记本和输入包，已有男女声录音可以复用，音素时长由预处理按新前端指纹重新对齐。
