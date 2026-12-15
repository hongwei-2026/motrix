"""Maintain a single GitHub issue summarizing Mozi tasks and pull requests."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone


REPO = os.environ["GITHUB_REPOSITORY"]
TOKEN = os.environ["GITHUB_TOKEN"]
API = "https://api.github.com"
MILESTONE_TITLE = "Mozi SuperMimic & Sim2Sim"

LABELS = {
    "project:mozi": ("1f6feb", "Mozi 项目任务或 PR"),
    "role:assets": ("8250df", "成员 1：模型、执行器与资产"),
    "role:training": ("bf8700", "成员 2：动作重定向与训练"),
    "role:sim2sim": ("0e8a16", "成员 3：Sim2Sim、评测与集成"),
    "status:blocked": ("d73a4a", "被依赖或外部条件阻塞"),
    "status:review": ("fbca04", "已有结果，等待验收"),
    "dashboard:mozi": ("5319e7", "Mozi 自动进度看板"),
}

ROLE_LABELS = ("role:assets", "role:training", "role:sim2sim")
ROLE_TITLES = {
    "role:assets": "成员 1：模型与资产",
    "role:training": "成员 2：动作与训练",
    "role:sim2sim": "成员 3：Sim2Sim 与评测",
    "unassigned": "公共集成或尚未分工",
}


def api(method: str, path: str, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "mozi-progress-dashboard",
        },
    )
    try:
        with urllib.request.urlopen(request) as response:
            raw = response.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")
        raise RuntimeError(f"GitHub API {method} {path}: {error.code} {detail}") from error


def labels_of(item):
    return {label["name"] for label in item.get("labels", [])}


def ensure_labels():
    existing = {row["name"] for row in api("GET", f"/repos/{REPO}/labels?per_page=100")}
    for name, (color, description) in LABELS.items():
        if name not in existing:
            api(
                "POST",
                f"/repos/{REPO}/labels",
                {"name": name, "color": color, "description": description},
            )


def milestone():
    rows = api("GET", f"/repos/{REPO}/milestones?state=all&per_page=100")
    match = next((row for row in rows if row["title"] == MILESTONE_TITLE), None)
    if match:
        return match
    return api(
        "POST",
        f"/repos/{REPO}/milestones",
        {
            "title": MILESTONE_TITLE,
            "description": "Mozi 构型、SuperMimic 全量训练、MotrixSim Sim2Sim 与后续真机预检。",
        },
    )


def classify_role(item):
    labels = labels_of(item)
    return next((role for role in ROLE_LABELS if role in labels), "unassigned")


def auto_label_pull_request(event):
    pull = event.get("pull_request")
    if not pull:
        return
    head = pull["head"]["ref"].lower()
    title = pull["title"].lower()
    labels = labels_of(pull)
    is_mozi = head.startswith("mozi/") or "[mozi]" in title or "project:mozi" in labels
    if not is_mozi:
        return

    wanted = {"project:mozi"}
    if any(token in head for token in ("asset", "contract", "model")):
        wanted.add("role:assets")
    elif any(token in head for token in ("train", "retarget", "motion")):
        wanted.add("role:training")
    elif any(token in head for token in ("sim2sim", "eval", "motrix")):
        wanted.add("role:sim2sim")
    api(
        "POST",
        f"/repos/{REPO}/issues/{pull['number']}/labels",
        {"labels": sorted(wanted)},
    )


def dashboard_issue(milestone_number):
    rows = api(
        "GET",
        f"/repos/{REPO}/issues?state=all&labels=dashboard%3Amozi&per_page=100",
    )
    if rows:
        issue = rows[0]
        if issue["state"] != "open":
            issue = api(
                "PATCH", f"/repos/{REPO}/issues/{issue['number']}", {"state": "open"}
            )
        return issue
    return api(
        "POST",
        f"/repos/{REPO}/issues",
        {
            "title": "[Mozi] 项目协作与实时进度看板",
            "body": "自动看板初始化中……",
            "labels": ["dashboard:mozi", "project:mozi"],
            "milestone": milestone_number,
        },
    )


def item_line(item, is_pr=False):
    state = item["state"]
    if is_pr and item.get("merged_at"):
        icon = "✅"
        state_text = "已合并"
    elif state == "closed":
        icon = "✅"
        state_text = "已关闭"
    elif item.get("draft"):
        icon = "📝"
        state_text = "草稿"
    elif "status:blocked" in labels_of(item):
        icon = "⛔"
        state_text = "阻塞"
    else:
        icon = "🟡"
        state_text = "进行中"
    kind = "PR" if is_pr else "任务"
    return f"- {icon} {kind} [#{item['number']}]({item['html_url']}) {item['title']}（{state_text}）"


def build_body(tasks, pulls):
    completed = sum(row["state"] == "closed" for row in tasks)
    total = len(tasks)
    percent = round(completed * 100 / total) if total else 0
    merged = sum(bool(row.get("merged_at")) for row in pulls)
    open_pulls = sum(row["state"] == "open" for row in pulls)
    blocked = sum("status:blocked" in labels_of(row) for row in tasks + pulls)
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        "# Mozi SuperMimic & Sim2Sim 协作看板",
        "",
        "> 本 Issue 由 GitHub Actions 自动更新。请通过任务 Issue 和 PR 汇报进度，不要手工修改汇总区。",
        "",
        "## 总体进度",
        "",
        f"**任务完成 {completed}/{total}（{percent}%） · 开放 PR {open_pulls} · 已合并 PR {merged} · 阻塞 {blocked}**",
        "",
        "工作方法：[协作说明](https://github.com/"
        + REPO
        + "/blob/main/.github/MOZI_COLLABORATION.md) · "
        "[新建任务](https://github.com/"
        + REPO
        + "/issues/new?template=mozi-task.yml) · "
        "[汇报进度或阻塞](https://github.com/"
        + REPO
        + "/issues/new?template=mozi-progress.yml)",
        "",
    ]

    for role in (*ROLE_LABELS, "unassigned"):
        role_tasks = [row for row in tasks if classify_role(row) == role]
        role_pulls = [row for row in pulls if classify_role(row) == role]
        lines.extend([f"## {ROLE_TITLES[role]}", ""])
        if not role_tasks and not role_pulls:
            lines.append("- 暂无任务或 PR")
        else:
            lines.extend(item_line(row) for row in role_tasks)
            lines.extend(item_line(row, is_pr=True) for row in role_pulls)
        lines.append("")

    lines.extend(
        [
            "## 使用规则",
            "",
            "- 新工作先建任务 Issue，并选择一个角色标签。",
            "- PR 使用 `mozi/...` 分支，在正文写 `Closes #任务号`。",
            "- 有日志、JSON、截图、视频或 checkpoint SHA256 才算可验收进度。",
            "- 阻塞时加 `status:blocked`，并在 Issue 写明需要谁提供什么。",
            "- 不完整评测、NaN 和未复现的口头结果不能计为完成。",
            "",
            f"最后自动更新：{updated}",
        ]
    )
    return "\n".join(lines)


def main():
    ensure_labels()
    ms = milestone()
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if event_path and os.path.exists(event_path):
        with open(event_path, encoding="utf-8") as stream:
            auto_label_pull_request(json.load(stream))

    dashboard = dashboard_issue(ms["number"])
    issues = api(
        "GET",
        f"/repos/{REPO}/issues?state=all&milestone={ms['number']}&per_page=100",
    )
    tasks = [
        row
        for row in issues
        if "pull_request" not in row
        and row["number"] != dashboard["number"]
        and "project:mozi" in labels_of(row)
    ]
    all_pulls = api("GET", f"/repos/{REPO}/pulls?state=all&per_page=100&sort=updated")
    pulls = [
        row
        for row in all_pulls
        if "project:mozi" in labels_of(row) or row["head"]["ref"].startswith("mozi/")
    ]
    body = build_body(tasks, pulls)
    api(
        "PATCH",
        f"/repos/{REPO}/issues/{dashboard['number']}",
        {"body": body, "milestone": ms["number"]},
    )
    print(f"Updated dashboard issue #{dashboard['number']}")


if __name__ == "__main__":
    main()

