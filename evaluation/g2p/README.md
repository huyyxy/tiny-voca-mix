# 文字转音素评测

[dataset.jsonl](dataset.jsonl) 是普通话目标字评测集，每行用完整原句评一个字。当前共 342,319 条。其中 G2PL 有 57,000 条，按原顺序合并，保留重复样本。两处标签冲突已应用此前冻结的离线裁决。来源、版本和裁决可在这里核对。[G2PL 数据版本](https://github.com/whzikaros/g2pL/tree/2d8b8ce8a28e4b204811558ab66a056159540abd/data) · [上游许可证](https://github.com/whzikaros/g2pL/blob/2d8b8ce8a28e4b204811558ab66a056159540abd/LICENSE) · [冲突记录](references/g2pl-conflicts.json)

## AISHELL-3 实读音子集

AISHELL-3 官方提供 88,035 条录音及其汉字和拼音转写。本项目从官方两个 `content.txt` 中派生多音字子集。当前包含 270 个字种、73,020 条录音、70,824 种不同正文、198,746 个目标字位置。每个位置按录音计一次，保留原始录音名和实读音。合并评测只需文本标注。[官方介绍](https://www.openslr.org/93/) · [固定版本与许可证](https://huggingface.co/datasets/AISHELL/AISHELL-3/tree/f20d5db4a31fe779ef07bb1af4ea92da5c786622)

筛选时先查同一单字在语料中实际出现的拼音，再与 CVTE-Poly 项目发布的候选读音取交集。交集中有两种或更多带调拼音就入选；随后保留该字所有单字标注位置的原始读音，包括轻声和变调。多字共用一个拼音的标注（如儿化词）只用作上下文。语料选择独立于待测前端的预测。[候选读音词表](https://github.com/NewZsh/polyphone/blob/9fd7524e6a07e94107f681a8ba735f21df79be61/data/POLYPHONIC_CHARS.txt)

使用上述固定版本的文件，可重新导出这一来源的记录：

```sh
python evaluation/g2p/extract_aishell3.py POLYPHONIC_CHARS.txt train/content.txt test/content.txt > aishell3.jsonl
```

## 修订版 CPP 本调评测

原始 CPP 从中文维基百科抽句，两位中文母语标注者分别为同一目标字选音，只保留意见一致的句子。CVTE-Poly 作者依据《现代汉语词典》第七版复核部分标签并剔除单音字。这里采用其仓库的 `data/cpp`，共 86,629 条。以原句和目标字位逐条对照原版 99,264 条，有 12,635 条被移除，345 条保留记录的标签发生改变。修订版包含 540 个目标字，其中 197 个字在该版本里只出现一种参考读音，总命中率对罕见读音的表现不敏感。[原始论文](https://www.isca-archive.org/interspeech_2020/park20c_interspeech.pdf) · [修订论文](https://www.isca-archive.org/interspeech_2023/zhang23h_interspeech.pdf) · [修订版固定数据](https://github.com/NewZsh/polyphone/tree/9fd7524e6a07e94107f681a8ba735f21df79be61/data/cpp)

合入时跳过与既有来源原句、目标字位完全相同的 56 条，新增 86,573 条，使用来源名 `CPP-revised`。55 条与既有 G2PL 读音一致。一处“王玄策出奔吐蕃”两者注音有别，保留先前 G2PL 的 bèn，CPP 的 bēn 未重复计分。所有新增参考读音来自修订版标签；拼音中的 `u:` 统一写作 `v`。录音与额外选音模型均不参与导入。

当前前端在新增样本上本调命中 77,193 / 86,573（89.17%）。按每个字在这批样本中的标签频次计算，低于该字最高频次的读音命中 5,955 / 7,724（77.10%）。按这批参考答案事后为每字固定选最高频读音，可命中 78,753 / 86,573（90.97%）。28 个对齐错误和 6 个前端错误均计入分母。

以下命令以已有 JSONL 为基础，仅导出尚未收录的目标位置：

```sh
python evaluation/g2p/extract_cpp.py /path/to/data/cpp evaluation/g2p/dataset.jsonl > cpp-new.jsonl
```

## 添加样本

向 dataset.jsonl 追加一行 UTF-8 JSON。例如：

```json
{"source":"产品错例","sentence":"会保留小数点。","target":"数","offset":4,"expected":"shu4"}
```

`source` 标明来源，`offset` 是目标字在原始句子中从 0 起算的 Unicode 字符位置，标点和空格也计数。`expected` 填目标字变调前的拼音，用数字 1–4 标声调，5 标轻声。录音实读音使用 `reference_level: "surface"`（JSON 字段），可用 `recording` 保存录音名。本调参考默认采用 `lexical`。同一句需要评多个位置时，每个位置各写一行。评测入口自动读取全部记录。

## 运行

安装项目的 Misaki 依赖后，从仓库根目录运行：

```sh
PYTHONPATH=src python evaluation/g2p/evaluate.py
```

程序按来源与标注类型计分。对于本调标签，报告本调和实际输出的命中数；对于录音实读音，只对实际输出计分。结果写入 `outputs/g2p/all.csv`，任一指标不匹配的记录写入 `differences.csv`。CSV 中的 `line` 对应输入 JSONL 的行号，从 1 起算。可用 `--data` 指定其他同格式文件，或用 `--output` 指定输出目录。

项目另有基于训练语料 ID 的历史双语读音和英文重音回归评测，使用 [evaluate_project.py](evaluate_project.py) 和 [冻结参考](references/)。[运行方法与历史结果](../../docs/misaki-reading-evaluation.md)
