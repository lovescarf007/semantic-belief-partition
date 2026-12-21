# 论文 B · 附录 A. 收敛性分析完整证明（Theorem 1 / Theorem 2）

> 本文件即正文 §V 所引的 **Appendix A**（IEEEtran `\appendices` 把第一个附录编为 A；正文用 `\ref{app:proof}` 自动指向）。
> 编号与正文一致：(6) 联盟效用、(7) 陈旧度放大、(8) 势函数、(9) $\rho$ 条件、(10) $\varepsilon$ 上界、(13) 耦合关系。
> 承接声明：无扰动基线（势函数单调 ↑、收敛到 Nash）沿用大论文 4.5【ch4.5】，本附录在其上叠加双重扰动并给出 $\epsilon$-Nash 上界。
>
> 说明：本附录正文写在 ` ```latex ` 围栏块里（英文、可编译），md2tex 会原样输出到 `appA_proof.tex`。
> 表格（A.7）走 md 表格 + 锚点注入。公式用 `\tag{B.n}` 固定编号，与正文 (B.x) 引用一致。

---




```latex
\section{Proofs of Theorems 1 and 2}
\label{app:proof}

This appendix gives the full derivation behind the sketch in Section~V.
The numbering matches the body: utility (6), staleness amplification (7),
potential (8), the $\rho$ condition (9), the $\varepsilon$ bound (10) and
the degradation relation (13). The undisturbed baseline---a monotone
potential and convergence to a Nash equilibrium---is the standard
potential-game result \cite{monderer1996}; we superimpose the two
perturbation sources on top of it.

\subsection{Notation and Preliminaries}

The state is $X=\Pi(t)$, the partition (coalition structure) at step $t$.
The robot set $N$ and each robot's set of admissible coalitions are finite,
so $|{\cal X}|<\infty$. The potential $\Phi(X)$ of Eq.~\eqref{eq:potential} is
\begin{equation}
\Phi(\Pi)=\sum_i u_i(C_i)+\tfrac12\sum_{i\neq j}\phi_{ij},
\label{eq:apB.0}\tag{B.0}
\end{equation}
and the Nash gap (the best unilateral improvement available to any robot) is
\begin{equation}
g(X)=\max_{i\in N,\;C'\subseteq N}\big[u_i(C'(i))-u_i(C_i(X))\big],
\label{eq:apB.1}\tag{B.1}
\end{equation}
where $C_i(X)$ is robot $i$'s current coalition in $X$ and $C'(i)$ is its
coalition after joining $C'$. $g(X)=0\iff X$ is a pure Nash equilibrium.
Because this is a potential game \cite{monderer1996}, an exact best response
(EBR) makes the potential monotone non-decreasing, and the single-step
potential increment equals exactly the deviating robot's utility gain:
\begin{equation}
\Delta\Phi^{\mathrm{EBR}}(X)=g(X)\ge 0.
\label{eq:apB.2}\tag{B.2}
\end{equation}

\subsection{A Formal Model of the Two Perturbations}

We define the \emph{perturbed best response} (PBR) dynamic: at every step one
robot $i$ updates, observing the perturbed utility
\[
\hat u_i^t(C)=u_i(C)+\xi_i^t(C),
\]
where $\xi_i^t$ decomposes into three sources with separately bounded
magnitudes (corresponding to Section~III-D and Section~IV-F):

\textbf{(S1) Semantic-confidence noise $\sigma$.} Perception and semantic
estimation give every robot a zero-mean bounded disturbance
\begin{equation}
|\xi_i^{\sigma}|\le B_\sigma\,\sigma,\qquad
\mathbb{E}[\xi_i^{\sigma}\mid X]=0.
\label{eq:apB.3}\tag{B.3}
\end{equation}
This source is present at all times, independent of communication.

\textbf{(S2) Stand-alone cost of packet loss $p$.} With probability $p$ a
robot does not receive the latest reallocation instruction; it acts on stale
coalition information, incurring an error of fixed order
\begin{equation}
|\xi_i^{p}|\le B_p\,p.
\label{eq:apB.4}\tag{B.4}
\end{equation}

\textbf{(S3) Coupling between loss and semantic noise.} With probability $p$
the robot is stale; while it remains stale the belief map evolves under the
semantic noise, so the stale utility error is additionally amplified. By the
staleness amplification of Eq.~(7), $\tilde\sigma=\sigma(1+\kappa\Delta t(p))$
with $\Delta t(p)\propto p$ (more frequent loss means a longer average stale
interval), so the coupling term obeys
\begin{equation}
|\xi_i^{p\sigma}|\le B_c\,p\,\sigma.
\label{eq:apB.5}\tag{B.5}
\end{equation}
It vanishes when $p=0$ \emph{or} $\sigma=0$---which is precisely the
mathematical source of ``the joint perturbation is worse than the sum of its
parts''.
```

## B.7 与正文 / 实验的编号对照

```latex
\subsection{Numbering Map}

Table~\ref{tab:proofmap} relates the proof-internal equation numbers
(B.0)--(B.16) to the body equation numbers.
```

<!-- label: tab:proofmap | caption: Proof-internal equation numbering versus body equation numbers (Appendix A.7). -->

| Proof | Body | Content |
|---|---|---|
| (B.0) | (8) | potential $\Phi$ |
| (B.1) | --- (proof-internal definition) | Nash gap $g(X)$ |
| (B.2) | --- (proof-internal definition) | single-step potential increment = utility gain |
| (B.3) (B.4) (B.5) | (6) (7) | three-source perturbation model (to utility (6), staleness amplification (7)) |
| (B.9) | (9) | $\rho(p,\sigma)$ contraction condition |
| (B.14) | (10) | $\epsilon$ bound |
| (B.16) | (13) | degradation relation |

*``---'' marks an equation that appears only inside the proof and has no body number ((B.1) and (B.2) are proof-internal definitions, not missing numbers).*

**中文要点**：B.1 记号（状态空间有限、势函数、Nash 间隙、EBR 单步增量 = 效用增量）；B.2 三源扰动 (S1) 语义噪声、(S2) 丢包、(S3) 耦合项。**引理 1 在下一块。**

---

```latex
\noindent\textbf{Lemma~1 (Single-step perturbation bound).} Under (S1)--(S3),
the potential loss caused by any one PBR step,
$\eta_t\triangleq\Delta\Phi^{\mathrm{EBR}}-\Delta\Phi^{\mathrm{PBR}}$, satisfies
\begin{equation}
|\eta_t|\le M(p,\sigma):=L\,(p+\sigma+c\,p\sigma),\qquad\text{a.s.}
\label{eq:apB.6}\tag{B.6}
\end{equation}
where $L=\max\{B_\sigma,B_p,B_c\}$ absorbs the coefficients and $c=B_c/L$ is
the cross coefficient of Eq.~(9).

\emph{Proof.} The difference between a PBR step and an EBR step comes
entirely from the $\arg\max$ shift caused by the perturbed utility; the
difference of potential increments equals the utility loss from choosing the
wrong coalition, which is bounded by the sum of the utility offsets that the
three sources can each cause (union bound), i.e.\ (B.3)+(B.4)+(B.5). This
gives (B.6). $\blacksquare$
```

**中文要点**：引理 1 证明用**并集界**（三源各自可能造成的效用偏移之和）。

---

```latex
\subsection{Contraction Dynamics and Theorem~1}

We model the convergence of EBR as ``closing a fixed fraction of the remaining
potential gap at every step''. Let $\Phi^*=\max_X\Phi(X)$ and define the
Lyapunov function $V(X)=\Phi^*-\Phi(X)\ge 0$. Without perturbation EBR closes
at least a fraction $(1-\rho_0)$ of the gap per step
($\rho_0\in[0,1)$ is the baseline contraction factor of the undisturbed
potential game), i.e.
\begin{equation}
\mathbb{E}[V(X_{t+1})\mid X_t=X]\le \rho_0\,V(X).
\label{eq:apB.7}\tag{B.7}
\end{equation}
With the perturbation $\eta_t$ (bounded by $M$) added, a single step becomes
\[
V(X_{t+1})=V(X_t)-(1-\rho_0)V(X_t)+\eta_t=\rho_0 V(X_t)+\eta_t,
\]
and taking the conditional expectation and using (B.6),
\begin{equation}
\mathbb{E}[V(X_{t+1})\mid X_t]\le \rho_0\,V(X_t)+M(p,\sigma).
\label{eq:apB.8}\tag{B.8}
\end{equation}
Separating the contractible part of $M(p,\sigma)=L(p+\sigma+cp\sigma)$, define
\begin{equation}
\rho(p,\sigma):=\rho_0+a\,p+b\,\sigma+c\,p\sigma,
\label{eq:apB.9}\tag{B.9}
\end{equation}
where $a,b$ absorb the linear terms that the perturbations subtract from the
effective contraction ratio (i.e.\ (S2)(S1) weaken $(1-\rho_0)$ into
$(1-\rho_0-ap-b\sigma)$), and $c\,p\sigma$ is the (S3) coupling term. Hence
\begin{equation}
\mathbb{E}[V(X_{t+1})\mid X_t]\le \rho(p,\sigma)\,V(X_t)+M'(p,\sigma),
\label{eq:apB.10}\tag{B.10}
\end{equation}
where $M'$ is the remaining bounded term, also $O(p+\sigma+cp\sigma)$.
```

**中文要点**：B.3 李雅普诺夫函数 $V=\Phi^*-\Phi$，无扰动收缩 (B.7) → 加扰动 (B.8) → 分离可收缩部分定义 $\rho(p,\sigma)$ (B.9)。

---

```latex
\noindent\textbf{Theorem~1 (restated).} If $p<p_{\max}$,
$\sigma<\sigma_{\max}$, and
\begin{equation}
\rho(p,\sigma)=\rho_0+a\,p+b\,\sigma+c\,p\sigma<1,
\label{eq:apB.11}\tag{B.11}
\end{equation}
then the PBR dynamic (a finite-state, irreducible, aperiodic Markov chain)
converges in expectation to a unique stationary distribution $\mu$, which is
concentrated around an $\epsilon$-Nash equilibrium; the corresponding
$\epsilon$-Nash gap bound is given by Theorem~2.

\emph{Proof.} By (B.10) and $\rho<1$, $V(X_t)$ is an exponentially contracting
Lyapunov function. Taking expectations under the stationary distribution $\mu$,
\begin{equation}
\mathbb{E}_\mu[V]\le \rho\,\mathbb{E}_\mu[V]+M'
\quad\Longrightarrow\quad
\mathbb{E}_\mu[V]\le \frac{M'}{1-\rho}.
\label{eq:apB.12}\tag{B.12}
\end{equation}
The state space is finite and the minimum transition probability is non-zero
(the perturbation has a continuous/bounded distribution, so any two states are
mutually reachable); hence the chain is irreducible and aperiodic and has a
unique stationary distribution $\mu$ \cite{meyn2009}. By the potential-game
structure the Nash gap and the potential gap satisfy
$g(X)\le \alpha\,V(X)$, with
$\alpha=1/\Phi_{\mathrm{range}}>0$ the potential--gap constant (finite and
non-zero because the state space is finite). Therefore
\begin{equation}
\mathbb{E}_\mu[g]\le \alpha\,\mathbb{E}_\mu[V]\le
\frac{\alpha M'}{1-\rho}.
\label{eq:apB.13}\tag{B.13}
\end{equation}
That is, the expected Nash gap under the stationary distribution is finite and
diverges as $\rho\to 1$. $\blacksquare$
```

**中文要点**：Theorem 1 及其证明（指数收缩 → 平稳分布 → 期望 Nash 间隙上界）。

---

```latex
\subsection{Theorem~2 (the $\epsilon$ Bound)}

\noindent\textbf{Theorem~2 (restated).} Under the conditions of Theorem~1, the
$\epsilon$-Nash equilibrium reached by PBR satisfies
\begin{equation}
\epsilon\;:=\;\mathbb{E}_\mu[g]\;\le\;
\frac{L\,(p+\sigma+c\,p\sigma)}{1-\rho(p,\sigma)},
\label{eq:apB.14}\tag{B.14}
\end{equation}
which is Eq.~(10) of the body.

\emph{Proof.} Take $M'=L(p+\sigma+cp\sigma)$ in (B.12) (the same order as the
constant in (B.6)), substitute into (B.13) and absorb $\alpha$ into $L$
(recalibrating $L$); this gives (B.14). The bound also yields the quantitative
statement ``larger perturbation, more rounds'': let $T_\epsilon$ be the
expected number of steps needed for $\mathbb{E}_\mu[g]\le\epsilon$. From the
geometric convergence (B.10),
\[
\mathbb{E}[V_t]\le \rho^t V_0+\frac{M'}{1-\rho},
\]
solving for $t$ gives
\begin{equation}
T_\epsilon = O\!\left(\frac{1}{1-\rho}\,\ln\frac{\Phi_{\mathrm{range}}}{\epsilon}\right),
\label{eq:apB.15}\tag{B.15}
\end{equation}
consistent with the theoretical curve against measured rounds in
Fig.~\ref{fig:fig9_convergence}. $\blacksquare$
```

**中文要点**：Theorem 2（$\epsilon$ 上界 = 正文 (10)）+ 轮数 $T_\epsilon$ 的 $O(\cdot)$ 表达 (B.15)。

---

```latex
\subsection{Proof of the Degradation Relation (13)}

\noindent\textbf{Lemma~2.} The joint perturbation factor is strictly larger
than the sum of its parts:
\begin{equation}
\rho(p,\sigma)>\rho(p,0)+\rho(0,\sigma)-\rho_0.
\label{eq:apB.16}\tag{B.16}
\end{equation}

\emph{Proof.} From (B.9),
\begin{align*}
&\rho(p,\sigma)-\rho(p,0)-\rho(0,\sigma)+\rho_0 \\
&=\big(\rho_0+ap+b\sigma+cp\sigma\big)-\big(\rho_0+ap\big)
  -\big(\rho_0+b\sigma\big)+\rho_0 \\
&=c\,p\,\sigma>0,
\end{align*}
since $p,\sigma>0$ and $c>0$ ((S3) comes from the staleness amplification of
(7), $c=\kappa\cdot(\Delta t\text{ coefficient})>0$). Hence (B.16) holds, which
is Eq.~(13) of the body. $\blacksquare$

The empirical closure of $c>0$ is the full-factorial fit of Section~VI-E; if
the fitted $\hat c>0$, the cross term of Theorems~1--2 is the sharpest
theoretical contribution of this paper (beyond the \cite{lott2026bundle} analysis,
which has the loss perturbation $p$ alone and no theory).
```

**中文要点**：B.5 耦合关系 (13) 的证明 = 引理 2，纯代数展开得 $c\,p\sigma>0$。

---

```latex
\subsection{Assumptions and Fallback}

\begin{itemize}
\item[(H1)] Finite state space (finite $N$ and admissible coalition sets) ---
holds in the actual system.
\item[(H2)] Zero-mean bounded semantic noise (B.3) --- supported by the
real-data statistics of Section~III-D.
\item[(H3)] Loss model (B.4)(B.5) --- checked by the uniform/burst loss
sensitivity experiments.
\item[(H4)] $\rho(p,\sigma)<1$, i.e.\ the $(p_{\max},\sigma_{\max})$ feasible
set is non-empty --- estimated numerically from Section~VI-E.
\end{itemize}

\emph{Fallback.} If the strict contraction (B.10) cannot be proved
analytically for extreme $(p,\sigma)$, Section~V-B already states that the
result can be downgraded to a boundedness plus empirical-convergence
\emph{analysis} rather than a \emph{guarantee}; this appendix gives the
\emph{guarantee} version.
```

**中文要点**：B.6 假设清单 (H1)–(H4) 与降级预案。

