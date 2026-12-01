import { useState } from "react";
import { useText } from "../../data/i18n";
import letter from "../../data/showcase-r1.txt?raw";
import letterUrl from "../../data/showcase-r1.txt?url";
import { Tabs, Panel } from "../Controls";
import { FigureIcon } from "../FigureIcon";

const questions = [
  ["Would offsets binned into ranges beat continuous offsets even if order were irrelevant?", "如果顺序无关，把偏移量分桶还会优于连续表示吗？"],
  ["Which input tells a blue square apart from a square beside something blue?", "哪项输入能区分蓝色方块与蓝色物体旁的方块？"],
  ["Could a mislabeled property erase the effect of binding?", "标错属性会抵消绑定带来的优势吗？"],
  ["Please distinguish the motivation for a discrete code from a mathematical guarantee.", "请区分使用离散编码的动机和数学保证。"],
] as const;

// Use the registered letter verbatim; only the question headings and citation styling change.
const answers = letter.trim().split(/^R1-Q\d{2}\r?$/m).slice(1);
const translations = [
  [
    "顺序无关时，分桶可能有帮助，但结果也包含反例。对符号不变的目标 1[abs(d)>0.5]，高噪声下连续与量化偏移的平均测试错误率分别为 0.220833 和 0.188333；量化减连续为 −0.032500，即改善 3.25 个百分点。低噪声下却分别为 0.050833 和 0.105833，量化反而恶化 5.50 个百分点。高噪声下两者的标准差分别为 0.016646 和 0.060536，低噪声下为 0.010408 和 0.057027 [E001; C001]。因此，顺序无关并不意味着量化占优。",
    "有序条件下的结果也不一致：低噪声下连续与量化的平均错误率分别为 0.031667 和 0.018333，高噪声下则为 0.106667 和 0.159167。量化在前者改善 1.33 个百分点，在后者恶化 5.25 个百分点 [E001; C001]。这些比较只针对指定的单近邻分类器、八个分桶、相同的样本与固定的平局处理规则。汇总结果不能证明每个种子都获益，也不能证明差异具有统计显著性。",
  ],
  [
    "关键输入是可见对象的属性合取特征：是否有同一个可见对象同时具有描述中的颜色和形状。仅分别判断颜色、形状是否存在，无法知道属性属于哪个对象。以示意场景 [(蓝色, 方块), (红色, 圆形)] 为例，将 azure 归一为 blue 后，“azure square”为真；尽管场景里既有红色也有方块，“red square”仍为假。此例仅解释特征，不参与评估。",
    "在相同的基于场景真值过滤的负例上，caption_only、marginal_only 和 binding_grounded 在 seen_clean 的平均配对准确率依次为 0.498333、0.498333、1.000000；在 unseen_clean 为 0.481667、0.481667、1.000000 [E002; C002]。这支持对象级属性绑定在该模拟任务中有用，却不证明模型理解“旁边”：输入只有对象属性，没有空间邻接特征。binding_grounded 在 synonym_shift 上取得 1.000000 时，解析器已知别名字典，不能由此声称对任意同义词都能泛化 [E002; C002]。",
  ],
  [
    "观测到错误属性会破坏绑定证据。在此协议中，property_noise 以 0.25 的概率独立替换每个可见对象的颜色，描述的真值仍由未改变的潜在场景定义。错误观测因此可能抹去真实的属性组合，或凭空引入错误组合，却不改变正确答案。",
    "性能下降明显，但观测到的绑定优势未消失。binding_grounded 的平均配对准确率从 seen_clean 的 1.000000 降至 property_noise 的 0.873333（标准差 0.036171）；marginal_only 与 caption_only 分别为 0.505000 和 0.498333。绑定组的对象错误率为 0，关联错误率为 0.126667。在 combined_noise 下三组依次为 0.745000、0.488333、0.498333，绑定组的两类错误率为 0.163333 和 0.091667 [E002; C002]。这些分类按目标形状是否可见来划分配对错误，并不能证明内部因果机制。更强或定向的属性破坏能否抹去优势，尚未测试。",
    "如果“标错”指的是负训练样本的标签错误，另有对照。binding_unchecked、binding_canonical 和 binding_grounded 的平均训练假负例率分别为 0.655556、0.497222 和 0。规范化过滤排除与目标等价的别名，却可能保留另一个对象的真实描述；基于真值的过滤则排除潜在场景中所有为真的候选。这三组在 property_noise 下的配对准确率依次为 0.865000、0.880000、0.873333，在 combined_noise 下为 0.716667、0.745000、0.745000 [E002; C002]。",
    "消除假负例并不总能改善排序。三种绑定方法的假负例率不同，seen_clean 准确率却均为 1.000000。在遮挡条件下，未过滤组 0.900000 高于规范化组 0.893333 和真值过滤组 0.891667；property_noise 下规范化组也高于真值过滤组 [E002; C002]。真值过滤需要真实数据中未必可得的潜在场景真值。它是标签正确性上的理想对照，而不是排序准确率的经验上界。",
  ],
  [
    "离散编码的动机是一个可检验的猜想：粗化带噪偏移量会改变有限样本下的预测误差。粗化可能降低对微小观测差异的敏感度，但也会丢掉桶内信息、产生平局。证据支持的是条件相关的效果，不是数学保证：无序低噪声下恶化 5.50 个百分点，有序高噪声下恶化 5.25 个百分点，二者直接反驳量化无条件占优 [E001; C001]。",
    "符号不变性属于无序目标的定义，不自动属于八分桶表示。示意偏移量 −0.62 和 +0.62 的无序标签均为 1，有序标签却分别为 0 和 1；这些示意样本不参与评估。我们没有给出定理、泛化界，或其他桶数、分类器和数据分布下的结果。此类保证和更广的稳健性仍未得到验证。可辩护的结论仅限于 E001 中有好有坏的模拟结果 [C001]。",
  ],
];

function TypesetPassage({ text }: { text: string }) {
  return text.split(/(\[[EC]\d{3}(?:; [EC]\d{3})*\]|\d+\.\d+ (?:(?:percentage )?points|个百分点)|1\[abs\(d\)>0\.5\])/g).map((part, i) => {
    if (part.startsWith("[")) return <cite key={i}>{part}</cite>;
    if (part === "1[abs(d)>0.5]") return <span className="case-formula" key={i}>{part}</span>;
    return i % 2 ? <strong key={i}>{part}</strong> : part;
  });
}

export function ShowcaseReply() {
  const t = useText();
  const [selected, setSelected] = useState(0);
  const paragraphs = t(answers[selected].trim(), translations[selected].join("\n\n")).split(/\r?\n\r?\n/);
  const lead = paragraphs[0].match(/^.*?(?:。|\.(?=\s|$))/u)?.[0] ?? "";
  const body = [paragraphs[0].slice(lead.length).trimStart(), ...paragraphs.slice(1)].filter(Boolean);
  return (
    <section className="zone peach case-letter">
      <div className="case-letter-head">
        <h3><FigureIcon name="edit" />{t("04 · What the author wrote", "04 · 作者怎样回答")}</h3>
        <a href={letterUrl} download="reviewer_R1.txt">{t("Full original letter ↓", "下载整封英文原稿 ↓")}</a>
      </div>
      <Tabs id="showcase-reply" label={t("Reviewer questions", "审稿人的四个问题")} selected={selected} onSelect={setSelected}
        options={questions.map((_, i) => "R1-Q0" + (i + 1))} />
      <Panel id="showcase-reply" selected={selected}>
        <p className="case-question"><b>{t("Reviewer", "审稿人")}</b> {t(questions[selected][0], questions[selected][1])}</p>
        <div className="case-paper case-response">
          <small>{t("Author · Original draft v1", "作者 · 初稿 v1 的中文译文")}</small>
          {lead && <p className="case-lead">{lead}</p>}
          <div className="case-prose">{body.map((p, i) => <p key={i}><TypesetPassage text={p} /></p>)}</div>
        </div>
      </Panel>
    </section>
  );
}
