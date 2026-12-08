/**
 * ---
 * name: next-steps
 * description: Coordinator workflow — gather live git/gh/Issues/plan status, then recommend one concrete next delivery action
 * when_to_use: When the consultant or PM asks what to do next, or wants a status-backed next-steps plan. /next-steps
 * phase: Status -- Collect live SoT and write the executive status report
 * phase: Next -- Recommend one next action and which role to spawn
 * ---
 */

const runText = async (command) => {
  const out = await host.run(command).wait();
  const text = typeof out?.text === "string" ? out.text.trim() : "";
  const code = out?.exit?.code ?? out?.status ?? "?";
  return { code, text };
};

const readOr = async (path, fallback) => {
  try {
    return await host.read(path);
  } catch {
    return fallback;
  }
};

const activeIssueNumber = (issuesJson) => {
  try {
    const rows = JSON.parse(issuesJson);
    if (!Array.isArray(rows)) return null;
    const tagged = rows.filter((i) =>
      (i.labels || []).some((l) => (typeof l === "string" ? l : l?.name) === "active-plan"),
    );
    if (tagged.length === 1) return tagged[0].number;
    if (tagged.length > 1) return tagged[0].number; // PM should keep exactly one; report dump still lists all
  } catch {
    /* ignore */
  }
  return null;
};

const listPlanFiles = async () => {
  try {
    // host.list returns an array-like page of name strings; more pages via .next()
    const names = [];
    let cur = await host.list("docs/plans");
    while (cur) {
      for (const n of cur) names.push(n);
      cur = typeof cur.next === "function" ? await cur.next() : null;
    }
    return names;
  } catch {
    return [];
  }
};

const planPathForIssue = (issueNumber, planNames) => {
  if (!issueNumber) return null;
  const prefix = `${issueNumber}-`;
  const match = planNames.find((n) => n.startsWith(prefix) && n.endsWith(".md"));
  return match ? `docs/plans/${match}` : null;
};

export default async function nextSteps(args) {
  const focus =
    [args?.query, args?.objective, args?.focus].find((v) => typeof v === "string" && v.trim())?.trim() ??
    null;

  const [branch, fetchMain, mainTip, prs, issues] = await Promise.all([
    runText("git status -sb && git rev-parse --abbrev-ref HEAD && git rev-parse HEAD"),
    runText("git fetch origin main"),
    runText(
      "git log -1 --oneline origin/main; echo '---'; git rev-parse origin/main; echo '---'; git merge-base --is-ancestor HEAD origin/main; echo ancestor_exit:$?",
    ),
    runText(
      "gh pr list --state open --limit 30 --json number,title,reviewDecision,isDraft,baseRefName,headRefName",
    ),
    runText("gh issue list --state open --limit 50 --json number,title,labels,milestone"),
  ]);

  const planNames = await listPlanFiles();
  const activeNum = activeIssueNumber(issues.text);
  const planPath = planPathForIssue(activeNum, planNames);
  const planBody = planPath
    ? await readOr(planPath, `(missing ${planPath})`)
    : activeNum
      ? `(no docs/plans/${activeNum}-*.md yet — need planner)`
      : "(no Issue with label active-plan)";
  const pmContract = await readOr("pm/AGENTS.md", "(missing pm/AGENTS.md)");
  const workflowDoc = await readOr("docs/workflow.md", "(missing docs/workflow.md)");

  const soT = [
    "## Live gather (SoT)",
    "### git branch / status",
    `exit=${branch.code}\n${branch.text || "(empty)"}`,
    "### git fetch origin main",
    `exit=${fetchMain.code}\n${fetchMain.text || "(empty)"}`,
    "### origin/main tip",
    `exit=${mainTip.code}\n${mainTip.text || "(empty)"}`,
    "### open PRs (gh)",
    `exit=${prs.code}\n${prs.text || "(empty)"}`,
    "### open Issues (gh)",
    `exit=${issues.code}\n${issues.text || "(empty)"}`,
    "### active-plan label",
    activeNum != null ? `Issue #${activeNum}` : "(none — PM should label exactly one open delivery slice)",
    planPath ? `### active plan (${planPath})` : "### active plan",
    planBody,
    focus ? `### consultant focus\n${focus}` : null,
  ]
    .filter(Boolean)
    .join("\n\n");

  const statusOutcome = await host
    .agent(
      [
        "You are the factogent PM writing a short executive **status report** for the consultant.",
        "Use ONLY the live gather dump below as source of truth. Do not invent progress from memory.",
        "No PII, secrets, or owner/remote URLs.",
        "Follow the Status report reply template in pm/AGENTS.md: Loop, Open PRs, Active plan, Blockers, Next (one line only here — the Next phase will expand).",
        "Derive loop position: need plan | need audit/signoff | need implement | need review | need merge | blocked.",
        "If git status shows a branch other than main, say so explicitly while still reporting the origin/main tip.",
        "For open PRs: use reviewDecision/isDraft from the JSON to say await review vs await consultant merge.",
        "For open Issues: group as delivery slices vs audit findings vs plan-signoff threads (use labels/titles).",
        "Active slice = Issue with label active-plan; plan body = docs/plans/<n>-*.md. If the label is missing or the plan file is missing, say so.",
        "There is no docs/plans/next.md — do not ask for it.",
        "",
        "--- pm/AGENTS.md (Status report section is binding) ---",
        pmContract.slice(0, 12000),
        "",
        "--- live gather ---",
        soT,
      ].join("\n"),
      { label: "Status/report", readonly: true },
    )
    .wait();

  const statusText =
    statusOutcome.status === "completed"
      ? statusOutcome.text
      : `(status agent ${statusOutcome.status}: ${statusOutcome.text || "no reason given"})`;

  const nextOutcome = await host
    .agent(
      [
        "You are the factogent coordinator (PM). Given the status report and live SoT, recommend **what to do next**.",
        "Hard rules:",
        "- Do not merge PRs. Consultant merges.",
        "- Do not spawn implementor/reviewer/auditor in this answer — only recommend which role and with what contract/prompt.",
        "- Prefer one concrete next action. Ask the consultant at most one question if a real choice is required.",
        "- Keep PRs reviewably small. Prefer docs/process cleanup only when it unblocks delivery.",
        "- Planned feature slices need Issue → docs/plans/<n>-<slug>.md → auditor SIGNOFF before implement.",
        "- Small process/docs PRs may proceed without a new Issue.",
        "- Active slice is the Issue labeled active-plan (not next.md).",
        focus ? `- Consultant focus to honor if compatible: ${focus}` : "- No extra focus given; pick the highest-leverage unblocked step.",
        "",
        "Return exactly:",
        "1. **Recommended next** — one action (role + target Issue/PR/plan, or consultant merge of #N).",
        "2. **Why now** — one short paragraph from the status.",
        "3. **Spawn prompt** — ready-to-paste brief for that role (or 'consultant: merge PR #N' / 'consultant: choose between A vs B').",
        "4. **Not now** — up to three deferrals.",
        "",
        "--- status report ---",
        statusText,
        "",
        "--- docs/workflow.md (excerpt) ---",
        workflowDoc.slice(0, 8000),
        "",
        "--- live gather ---",
        soT,
      ].join("\n"),
      { label: "Next/recommend", readonly: true },
    )
    .wait();

  const nextText =
    nextOutcome.status === "completed"
      ? nextOutcome.text
      : `(next agent ${nextOutcome.status}: ${nextOutcome.text || "no reason given"})`;

  return ["# Status", statusText, "", "# Next steps", nextText].join("\n");
}
