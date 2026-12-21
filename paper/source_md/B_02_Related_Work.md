# 论文 B · §II. Related Work

> 结构：II-A 分区经典方法 / II-B 开放词汇感知用于规划 / II-C 退化通信下任务分配 + 必写划界段（Table I 四维对比，防 R3）。
> 划界核心：**语义在我们的方法里是分区的"决定者"，在已有方法里只是"加权项"**。

---

## II-A. Multi-Robot Exploration and Region Partition

```latex
\section{Related Work}

\subsection{Multi-Robot Exploration and Region Partition}

Classic region partition builds on Voronoi tessellation, frontier-based
exploration, and information-gain maximization
\cite{Voronoi-classic,frontier,infogain}. Task allocation among partitions
is handled by market mechanisms and coalition-formation games such as CBBA,
ACBBA, and HIPC \cite{CBBA,ACBBA,HIPC}, and by dynamic coalition formation
\cite{bezerra2024learning}. In all of these, \emph{semantics enters only as a scalar
weight} on the cost or utility of a cell; the tessellation itself is shaped
by geometry or frontier reachability and does not move when the semantic
target is re-specified.
```

> **中文要点**：句子 "semantics enters only as a scalar weight... changing the semantic target leaves the structure intact" 是 II-A 的划界句，直接对应 ¶2 的 "semantics becomes decoration"。II-A 之后必须接这句，否则 R1 第一问就会成立。

---

## II-B. Open-Vocabulary Perception for Planning

```latex
\subsection{Open-Vocabulary Perception for Planning}

Open-vocabulary maps let a robotGrounding-DINO/OWL-ViT \cite{GroundingDINO}
attach language-defined value to space. DIFF-IPPO \cite{karaf2026diffippo} plans
information paths on an open-vocabulary belief map with diffusion, and SAGR
\cite{ginting2024capability} assigns semantic regions via an LLM heuristic. Both are
complementary but distinct from us: DIFF-IPPO generates a \emph{trajectory},
not a partition, and does not perform multi-robot allocation; SAGR uses an
\emph{LLM heuristic} to assign regions and provides no convergence guarantee.
We instead derive the partition directly from the \emph{modal structure} of
the belief map and prove convergence of the resulting allocation.
```

> **中文要点**：DIFF-IPPO 和 SAGR 都是强相关但不同路线。划界要精准：DIFF-IPPO 生成轨迹（我们生成分区）、SAGR 用 LLM 启发式（我们有模态结构 + 收敛性）。这两句划界是 R3 的一半。

---

## II-C. Task Allocation under Degraded Communication

```latex
\subsection{Task Allocation under Degraded Communication}

Communication degradation is studied via bundle-length trade-offs measured on
real benchmarks \cite{lott2026bundle}, game-theoretic allocation with hub-aware
domains \cite{mendoza2024dynamic}, and decentralized navigation under lossy links
\cite{mao2024decentralized}. These works model \emph{communication} perturbation only;
none treats \emph{semantic-confidence drift}---the fact that a robot's belief
about a region's value becomes noisier as packets are lost and information
stales---as a distinct perturbation source, and none gives a convergence
analysis under their \emph{coupling}.
```

> **中文要点**：II-C 的划界是"只建模通信、未建模语义置信度漂移、缺耦合收敛性"。这三点正好对应贡献 3（联合扰动收敛性），一一对应。

---

---

## II-D. Semantic and Language-Goal Mapping

```latex
\subsection{Semantic and Language-Goal Mapping}

Two lines make semantics first-class in a robot's map. Open-vocabulary 3D
mapping attaches free-form language embeddings to geometric primitives
\cite{jatavallabhula2023conceptfusion,peng2023openscene,gu2024conceptgraphs},
so a scene can be queried by text instead of a fixed label set; visual
language maps exposed to a planner \cite{huang2023vlmaps} and task-driven
open-set scene graphs \cite{maggio2024clio,werby2024hierarchical} carry
this to planning. Closely related multi-robot variants communicate compact
open-vocabulary scene graphs instead of raw maps
\cite{gu2024mrcographs,wang2026semantic}. On the goal side, language
specifies what to look for: vision-language-action models translate a
goal into robot control \cite{brohan2023rt2,kim2024openvla},
LLM planners decompose a multi-robot mission into subtasks
\cite{kannan2025smartllm,mandi2024roco,nayak2024llamar}, and
aerial-ground teams have begun to pair a language goal with a shared map
\cite{cladera2024airground,zhang2025airground}. All of these use
language to \emph{label} or \emph{select} regions; the partition itself is
still geometric, and no guarantee accompanies the resulting allocation.
```

> **中文要点**：II-D 划界 = "语言只用来标注/选择，分区仍几何、无保证"。全部 key 已在 bib（RP7/RP8/RP9/RP13 组）。

---

## II-E. Convergence of Potential and Coalition Games

```latex
\subsection{Convergence of Potential and Coalition Games}

Our analysis lives in the potential-game tradition \cite{monderer1996}.
Without noise, coalition formation over a finite player set is a potential
game whose best-response dynamics reaches a Nash equilibrium
\cite{monderer1996}; the contraction argument below extends that baseline.
The stochastic
counterpart \cite{meyn2009} supplies the contraction and ergodicity
arguments we reuse, and the same machinery underlies learned coalition
dynamics \cite{bezerra2024learning}. Existing perturbation analyses
treat sources separately---packet loss alone \cite{lott2026bundle}, or
noise alone---and do not compose, because the two interact: we make the
interaction explicit with the cross term $c\,p\sigma$ and its derived
degradation relation, Eq.~\ref{eq:coupling}.
```

> **中文要点**：II-E 划界 = "单源界不可加，必须联合界"。引用只用 bib 既有键（monderer1996 / ch4.5 / meyn2009 / RP13_BezerraLearning07 / RP13_LottBundle08）。

---

---

## II-F. Aerial-Ground Teams

```latex
\subsection{Aerial-Ground Teams}

Heterogeneous aerial-ground teams pair the endurance of a UGV with the
vantage point of a UAV. Early systems co-localize, map and patrol with the
two platforms \cite{queralta2020vio,oubbati2024uavugv},
and the same aerial vantage is used to give the ground agent a
long-range, semantically labelled view of the terrain
\cite{miller2021stronger,gao2024meeting}. Planning for such teams is
cooperative rather than hierarchical
\cite{chai2024cooperative}, and recent work pushes coordination into
language-conditioned and data-driven regimes
\cite{liu2022review,liu2023vision}. Benchmarks and datasets follow:
cooperative detection and tracking \cite{wang2026griffin}, a
cross-view geo-localization survey \cite{durgam2024crossview},
and large-scale air-ground collaboration data \cite{hou2025agcdrive}.
These works establish that an aerial view changes what the ground team
sees; the open question is how to turn that view into the partition that
allocates the team, which is what we target.
```

> **中文要点**：II-F 只写"空地协同已做很多，但都停在感知/规划层，没人把空中视角变成**分配用的分区**"。

---

## II-G. Confined-Space Exploration

```latex
\subsection{Confined-Space Exploration}

Confined spaces impose structural constraints that open-space methods do
not anticipate: subterranean teams must maintain connectivity while
exploring \cite{petrlik2023uavsbeneath}, and the same problem has
been surveyed for subterranean settings \cite{azpurua2023confined}.
Two developments are directly relevant. First, exploration with a
communication-relayed backbone returns when links are sparse
\cite{zhang2023mrtopomap}; second, semantics is becoming the search
criterion rather than an add-on \cite{asgharivaskasi2023semantic},
with active metric-semantic SLAM and semantics-aware inspection paths
\cite{tao2023active,dharmadhikari2023semantics}. The bottleneck raised
by confined spaces is structural: a single narrow passage can separate
two parts of the map, so a partition that ignores bottlenecks over-splits
the floorplan \cite{placed2023active,huang2022fael}. We make exactly
this bottleneck explicit (Eq.~\ref{eq:bottleneck}) and treat crossing it
as an allocation event.
```

> **中文要点**：II-G 引"受限空间+语义探索"，最后一句把 Eq. 2 的瓶颈定义接进来——表明我们不是泛泛说"受限"，而是给了 $R_e$ 这个量。

```latex
Table~\ref{tab:comparison} summarizes the differentiation on four axes that
matter for a confined-space aerial-ground team---partition, multi-robot
allocation, confined-space awareness and a convergence guarantee---and
positions this work relative to the closest lines of research above.
```

> **中文要点**：正文用 `\ref{tab:comparison}` 显式指向四维对比表（此前表只在正文里"摆着"、没被引用）。

---

## 必写划界段（四维对比表）

```latex
\begin{table*}[t]
\centering
\footnotesize
\caption{Differentiation from the closest related works.}
\label{tab:diff}
\label{tab:comparison}
\begin{tabular}{lcccc}
\toprule
Method & Partition? & Multi-robot? & Confined-space? & Convergence? \\
\midrule
Geometric Voronoi / frontier & \checkmark & \checkmark & -- & n/a \\
DIFF-IPPO \cite{karaf2026diffippo} & -- & -- & -- & trajectory only \\
SAGR \cite{ginting2024capability} & \checkmark & \checkmark & -- & -- (LLM heuristic) \\
Bundle-delay \cite{lott2026bundle} & -- & \checkmark & \checkmark & comm. only \\
\textbf{Ours} & \checkmark & \checkmark & \checkmark & \checkmark (joint) \\
\bottomrule
\end{tabular}
\end{table*}
```

> **中文要点**：
> - 本表是防 R3（"与 SAGR/DIFF-IPPO 区别"）的核心武器，放在 Related Work 末尾；正文用 `\ref{tab:comparison}` 指向。
> - 四个维度固定为：是否分区 / 是否多机 / 是否受限空间 / 是否理论保证。
> - 注意 DIFF-IPPO 的 "trajectory only" 和 SAGR 的 "LLM heuristic" 标注，是划界的精确落点。

---

## 本节自检清单

- [ ] II-A 划界句"semantics as scalar weight, change target -> structure intact"已写
- [ ] II-B 区分 DIFF-IPPO（轨迹）/ SAGR（LLM 启发式）与本文（模态结构 + 收敛）
- [ ] II-C 指出"只通信、未语义漂移、缺耦合收敛"
- [ ] II-D 指出"语言只标注/选择，分区仍几何、无保证"
- [ ] II-E 指出"单源界不可加，需要 \(c\,p\sigma\) 联合界"
- [ ] II-F / II-G 补足空地协同与受限空间两条线（文献 >= 45 条）
- [ ] 四维对比表已放 Related Work 末，正文用 `\ref{tab:comparison}` 指向
- [ ] 所有划界引用为**已发表版本**（DIFF-IPPO / SAGR / RP13_08 / RP13_03 / RP13_04 / RP13_07）

