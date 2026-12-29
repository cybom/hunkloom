(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const data = JSON.parse($("payload").textContent);
  const files = data.candidates;
  let zh = location.hash === "#zh";
  const t = (en, cn) => (zh ? cn : en);
  const format = (n) => n.toLocaleString("en-US");
  const labels = {
    modified: "改动",
    added: "新增",
    deleted: "删除",
    source: "源码",
    patch: "补丁",
    outline: "大纲",
    matches: "匹配片段",
    focus: "关注",
    caller: "调用方",
    dependency: "依赖",
    test: "测试",
    query: "关键词",
    "2 hops": "间接关联",
    "3 hops": "三级关联",
    unchanged: "未改动",
  };
  const label = (k) => (zh ? labels[k] || k : k.charAt(0).toUpperCase() + k.slice(1));
  const palette = ["#6750d8", "#168071", "#5084cd", "#a9afc0"];
  const group = (f) => (f.state !== "unchanged" ? 0 : f.reasons.includes("test") ? 1 : 2);
  const short = (p) => p.split("/").at(-1);
  const kind = (f) => (f.path.endsWith(".md") ? "doc" : f.reasons.includes("test") ? "test" : "code");
  const options = files.map((c, i) => Math.max(data.selection[i], 0));
  let included = data.selection.map((i) => i >= 0);
  let budget = data.budget;
  let current = Math.max(0, included.indexOf(true));
  let tab = "file",
    only = false,
    timer;
  const el = (tag, cls, str) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (str != null) n.textContent = str;
    return n;
  };
  const icon = (name) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "ico");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(svg.namespaceURI, "use");
    use.setAttribute("href", "#i-" + name);
    svg.append(use);
    return svg;
  };
  const variant = (i) => files[i].options[options[i]];
  const prompt = () => data.header + files.map((f, i) => (included[i] ? variant(i).block : "")).join("");
  const unchanged = () => data.selection.every((s, i) => s === (included[i] ? options[i] : -1));
  function count() {
    const sum = files.reduce((v, f, i) => v + (included[i] ? variant(i).cost : 0), data.header_cost);
    if (unchanged()) return data.used;
    const text = prompt(),
      bytes = new TextEncoder().encode(text).length;
    if (data.encoding === "estimate") return Math.ceil((4 * bytes - 2 * Array.from(text).length) / 7);
    return data.encoding === "bytes" ? bytes : sum;
  }
  function toast(message) {
    $("toast").textContent = message;
    $("toast").hidden = false;
    clearTimeout(timer);
    timer = setTimeout(() => ($("toast").hidden = true), 3000);
  }
  function totals() {
    let used = count();
    const remaining = budget - used,
      empty = !included.some(Boolean);
    $("used").textContent = format(used);
    $("limit").textContent = format(budget);
    $("percent").textContent = Math.round((used / budget) * 100) + "%";
    $("remaining").textContent =
      remaining >= 0
        ? t(format(remaining) + " left", "剩余 " + format(remaining))
        : t(format(-remaining) + " over", "超出 " + format(-remaining));
    $("used").style.color = remaining < 0 ? "#b11a37" : "";
    $("save").disabled = $("copy").disabled = remaining < 0 || empty;
    $("notice").textContent = empty
      ? t("Select a file to export.", "请选择至少一个文件。")
      : remaining < 0
        ? t(
            "Over budget. Pick a shorter variant or increase the limit.",
            "已超出预算，请切换到更短的版本或增加预算。",
          )
        : !unchanged() && data.encoding.endsWith("_base")
          ? t(
              "Edited token counts add up separate blocks. Recheck with the CLI for an exact total.",
              "编辑后的分词数按块相加。精确总数请用命令行复核。",
            )
          : "";
    $("num").textContent = included.filter(Boolean).length + " / " + files.length;
    const patches = files.filter((_, i) => included[i] && variant(i).kind === "patch").length;
    $("ref").textContent =
      (data.example ? "railway / " : "") +
      data.base +
      " → " +
      t("working tree", "工作区") +
      "  ·  " +
      patches +
      "/" +
      data.changed_files +
      t(" patches", " 份补丁");
    const charges = [0, 0, 0, data.header_cost];
    files.forEach((f, i) => {
      if (included[i]) charges[group(f)] += variant(i).cost;
    });
    const names = zh
      ? ["改动", "测试", "上下文", "指令"]
      : ["Changes", "Tests", "Context", "Instructions"];
    $("bar").replaceChildren();
    $("legend").replaceChildren();
    const extent = Math.max(
      budget,
      charges.reduce((a, b) => a + b, 0),
    );
    charges.forEach((v, i) => {
      if (!v) return;
      const bar = el("span");
      bar.style.width = (v / extent) * 100 + "%";
      bar.style.background = palette[i];
      bar.title = names[i] + " · " + v;
      $("bar").append(bar);
      const n = el("span"),
        marker = el("i");
      marker.style.background = palette[i];
      n.append(marker, names[i] + " " + format(v));
      $("legend").append(n);
    });
  }
  function showFile(i, scroll = false) {
    current = i;
    tab = "file";
    render();
    if (scroll && innerWidth <= 800)
      document.querySelector(".detail").scrollIntoView({ block: "start" });
  }
  function list() {
    const container = $("files"),
      y = container.scrollTop;
    const search = $("search").value.toLowerCase().trim();
    container.replaceChildren();
    $("filter").setAttribute("aria-pressed", String(only));
    files.forEach((f, i) => {
      if ((only && !included[i]) || !f.path.toLowerCase().includes(search)) return;
      const row = el("div", "row" + (current === i ? " active" : "") + (included[i] ? "" : " off"));
      row.style.setProperty("--accent", palette[group(f)]);
      const box = el("input");
      box.type = "checkbox";
      box.checked = included[i];
      box.disabled = f.pinned;
      box.setAttribute("aria-label", t("Include ", "加入 ") + f.path);
      box.onchange = () => {
        included[i] = box.checked;
        render();
        $(`file-${i}`)?.querySelector("input")?.focus({ preventScroll: true });
      };
      row.id = `file-${i}`;
      const btn = el("button"),
        desc = el("span", "desc");
      const reason = f.reasons.includes("test") ? "test" : f.reasons[0];
      btn.title = f.path;
      btn.setAttribute("aria-pressed", String(current === i));
      desc.append(
        el("span", "name", f.path),
        el(
          "small",
          "",
          (f.pinned ? t("Pinned · ", "固定 · ") : "") + label(reason) + " · " + label(variant(i).kind),
        ),
      );
      btn.append(icon(kind(f)), desc, el("span", "cost", included[i] ? format(variant(i).cost) : "—"));
      btn.onclick = () => {
        showFile(i, true);
        if (innerWidth > 800) $(`file-${i}`).querySelector("button").focus({ preventScroll: true });
      };
      row.append(box, btn);
      container.append(row);
    });
    if (!container.children.length)
      container.append(el("p", "empty", t("No matching files.", "没有匹配的文件。")));
    container.scrollTop = y;
  }
  function code(block, patch) {
    const pre = el("pre");
    pre.tabIndex = 0;
    const lines = block.split("\n").slice(3, -2);
    let a = 0,
      b = 0;
    for (const line of lines) {
      const hunk = line.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)/);
      const row = el("span", "line");
      let str = line,
        num = "";
      if (!patch) {
        const hit = line.match(/^\s*(\d+) \| (.*)$/);
        if (hit) {
          num = hit[1];
          str = hit[2];
        }
      } else if (hunk) {
        a = +hunk[1];
        b = +hunk[2];
        row.classList.add("hunk");
      } else if ((!a && !b) || line.startsWith("\\")) row.classList.add("soft");
      else if (line.startsWith("-")) {
        row.classList.add("minus");
        num = a++;
      } else if (line.startsWith("+")) {
        row.classList.add("plus");
        num = b++;
      } else {
        num = b++;
        a++;
      }
      row.append(el("span", "ln", num));
      if (row.classList.length === 1 && str.length < 2000) {
        str
          .split(
            /\b(from|import|return|def|if|else|class|function|export|const|let|async|await|assert|raise|try|except)\b/,
          )
          .forEach((x, i) => row.append(i % 2 ? el("span", "kw", x) : x));
      } else row.append(str);
      pre.append(row);
    }
    return pre;
  }
  function preview() {
    const box = $("preview"),
      f = files[current],
      opt = variant(current);
    box.replaceChildren();
    box.scrollTop = 0;
    for (const b of $("tabs").children) b.setAttribute("aria-pressed", String(tab === b.dataset.tab));
    if (tab === "map") {
      map(box);
      return;
    }
    const meta = el("div", "meta");
    if (tab === "prompt") {
      meta.append(
        icon("doc"),
        el("strong", "", "review.md"),
        el("span", "tag", t("Export preview", "导出预览")),
      );
      box.append(meta, el("pre", "plain", prompt()));
      return;
    }
    meta.append(icon(kind(f)), el("strong", "", f.path), el("span", "tag", label(f.reasons[0])));
    if (!included[current]) {
      const add = el("button", "quiet", t("+ Include", "+ 加入"));
      add.onclick = () => {
        included[current] = true;
        render();
      };
      meta.append(add);
    }
    const select = el("select");
    select.setAttribute("aria-label", t("Source variant", "上下文版本"));
    f.options.forEach((o, i) =>
      select.add(new Option(label(o.kind) + " · " + format(o.cost), i, false, i === options[current])),
    );
    select.onchange = () => {
      options[current] = Number(select.value);
      render();
      $("preview").querySelector("select").focus();
    };
    meta.append(select);
    const trail = el("div", "trail");
    trail.append(icon("git"), t("Relevance", "关联原因"));
    f.trail.forEach((p, i) => {
      if (i) trail.append("→");
      const index = files.findIndex((item) => item.path === p);
      const n = el("button", "", short(p));
      n.title = p;
      n.disabled = index < 0 || index === current;
      n.onclick = () => showFile(index);
      trail.append(n);
    });
    if (f.matches.length) trail.append(t("Matched ", "命中 ") + f.matches.slice(0, 4).join(", "));
    if (f.redactions) trail.append(t("Masks ", "已遮盖 ") + f.redactions);
    box.append(meta, code(opt.block, opt.kind === "patch"), trail);
  }
  function map(box) {
    const panel = el("div", "map");
    const paths = new Map(files.map((f, i) => [f.path, i]));
    const columns = [[], [], [], []];
    files.forEach((f, i) => columns[Math.max(0, f.trail.length - 1)].push(i));
    const depth = Math.max(1, ...files.map((f) => f.trail.length));
    const coords = [],
      height = Math.max(...columns.map((col) => col.length)) * 66 + 28;
    columns.forEach((col, k) =>
      col.forEach((i, j) => (coords[i] = [10 + k * 206, (height - col.length * 66) / 2 + 10 + 66 * j])),
    );
    const node = (name, attrs) => {
      const n = document.createElementNS("http://www.w3.org/2000/svg", name);
      for (const [key, val] of Object.entries(attrs)) n.setAttribute(key, String(val));
      return n;
    };
    const svg = node("svg", {
      viewBox: "0 0 " + Math.max(610, depth * 206) + " " + height,
      role: "group",
      "aria-label": t("Context paths", "关联路径"),
    });
    for (const [i, f] of files.entries()) {
      const parent = paths.get(f.trail.at(-2));
      if (parent === undefined) continue;
      const [a, b] = coords[parent],
        [x, y] = coords[i];
      svg.append(
        node("path", {
          d: `M${a + 156} ${b + 23} C${a + 183} ${b + 23} ${x - 27} ${y + 23} ${x} ${y + 23}`,
          fill: "none",
          stroke: "#b4b9d8",
          "stroke-width": 1.7,
        }),
      );
    }
    files.forEach((f, i) => {
      const [x, y] = coords[i],
        name = short(f.path);
      const g = node("g", {
        class: "node",
        role: "button",
        tabindex: 0,
        "aria-label": f.path,
        transform: `translate(${x} ${y})`,
      });
      const title = node("title", {});
      title.textContent = f.path;
      const txt = node("text", { x: 10, y: 19 });
      txt.textContent = name.length > 18 ? name.slice(0, 16) + "…" : name;
      const desc = node("text", { x: 10, y: 36 });
      desc.style.fontSize = "10px";
      desc.style.fill = "#535a77";
      desc.textContent =
        label(f.reasons[0]) + " · " + (included[i] ? variant(i).cost : t("omitted", "未选"));
      g.append(
        title,
        node("rect", {
          width: 156,
          height: 46,
          rx: 7,
          fill: included[i] ? "#f5f4ff" : "white",
          stroke: included[i] ? palette[group(f)] : "#b3b7c5",
          "stroke-dasharray": included[i] ? "none" : "4 3",
        }),
        txt,
        desc,
      );
      g.onclick = () => showFile(i);
      g.onkeydown = (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          showFile(i);
        }
      };
      svg.append(g);
    });
    panel.append(
      el(
        "p",
        "",
        t(
          "Shortest paths from the change or focus files. Dashes mark excluded files. Select any node to inspect it.",
          "展示从改动或关注文件出发的最短关联路径。虚线表示未选中。选择节点查看文件。",
        ),
      ),
      svg,
    );
    box.append(panel);
  }
  function render() {
    totals();
    list();
    preview();
  }
  function translate() {
    document.documentElement.lang = zh ? "zh-CN" : "en";
    document
      .querySelectorAll("[data-en]")
      .forEach((n) => (n.textContent = zh ? n.dataset.zh : n.dataset.en));
    $("lang").textContent = zh ? "EN" : "中文";
    $("demo").hidden = !data.example;
    $("ref").textContent =
      (data.example ? "railway / " : "") + data.base + " → " + t("working tree", "工作区");
    $("query").textContent =
      data.query || t("Review changes and their callers.", "审阅代码改动和调用方。");
    $("unit").textContent =
      data.encoding === "estimate"
        ? t("Estimated tokens", "估算的 token 数")
        : data.encoding === "bytes"
          ? t("UTF-8 bytes", "UTF-8 字节")
          : data.encoding;
    $("search").placeholder = t("Find a file…", "查找文件…");
    $("foot").textContent =
      t(
        "Local report contains omitted code. Review the prompt before sharing.",
        "本地报告含未选代码。分享前请复核提示词。",
      ) +
      " · " +
      data.redactions +
      t(" masks in scan", " 处遮盖");
    const help = $("explain");
    help.replaceChildren(
      el(
        "p",
        "",
        t(
          "Run from a Git repository. The CLI selects one representation per file using changes, import distance, tests and query hits.",
          "在 Git 仓库中运行。命令行根据改动、依赖距离、测试和关键词，为每个文件挑选一种表示方式。",
        ),
      ),
      el("pre", "", "python -m hunkloom pack --base HEAD \\\n  --budget 4000 --html review.html"),
      el(
        "p",
        "",
        t(
          "Choose files and switch variants. Adjust the budget slider and press Refit to replace your selection. Reset restores the CLI result. Only the Prompt tab is exported.",
          "勾选文件并切换版本。滑动调整预算，点击重选可替换手工选择。重置会恢复初始方案。只有提示词页签中的内容会被导出。",
        ),
      ),
      el(
        "p",
        "",
        t(
          "The estimate is approximate. Use --encoding bytes for a byte cap, or install the optional tokenizer. Automatic masking can miss secrets.",
          "估算仅供参考。可用 --encoding bytes 限制字节数，或安装可选分词器。自动遮盖可能遗漏敏感内容。",
        ),
      ),
      el(
        "p",
        "",
        t("Scanned files", "扫描文件") +
          " · " +
          data.scanned +
          "  /  " +
          Object.entries(data.skipped)
            .map(([name, n]) => name + " " + n)
            .join(", "),
      ),
    );
    render();
  }
  $("lang").onclick = () => {
    zh = !zh;
    translate();
  };
  $("help").onclick = () => $("modal").showModal();
  document.querySelector(".close").onclick = () => $("modal").close();
  $("tabs").onclick = (e) => {
    if (e.target.dataset.tab) {
      tab = e.target.dataset.tab;
      preview();
    }
  };
  $("filter").onclick = () => {
    only = !only;
    list();
  };
  $("search").oninput = list;
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && e.target.tagName !== "INPUT" && !$("modal").open) {
      e.preventDefault();
      $("search").focus();
    }
  });
  $("budget").min = Math.min(128, budget);
  $("budget").max = Math.max(
    2 * budget,
    data.header_cost + files.reduce((s, f) => s + f.options.at(-1).cost, 0),
  );
  $("budget").value = budget;
  $("budget").oninput = (e) => {
    budget = Number(e.target.value);
    totals();
  };
  // Re-run the bounded planner in the browser without sending code anywhere.
  function refit(capacity) {
    const reserves = files.map((f) => (f.pinned ? Math.min(...f.options.map((o) => o.cost)) : 0));
    const spare = capacity - reserves.reduce((a, b) => a + b, 0);
    if (spare < 0) return null;
    const step = Math.max(1, Math.ceil(spare / 8192)),
      limit = Math.floor(spare / step);
    const parent = [];
    let scores = new Int32Array(limit + 1).fill(-1);
    scores[0] = 0;
    files.forEach((f, i) => {
      const next = new Int32Array(limit + 1).fill(-1),
        choices = new Int8Array(limit + 1).fill(-1);
      const opts = f.options.map((o, index) => ({
        index,
        units: Math.ceil((o.cost - reserves[i]) / step),
        value: o.value,
      }));
      if (!f.pinned) opts.push({ index: -1, units: 0, value: 0 });
      let best = -1;
      for (let k = 0; k <= limit; k++) {
        if (scores[k] <= best) continue;
        best = scores[k];
        for (const opt of opts) {
          const cost = k + opt.units,
            score = best + opt.value;
          if (cost <= limit && score > next[cost]) {
            next[cost] = score;
            choices[cost] = opt.index;
          }
        }
      }
      scores = next;
      parent.push(choices);
    });
    let pos = 0;
    for (let j = 1; j <= limit; j++) if (scores[j] > scores[pos]) pos = j;
    if (scores[pos] <= 0) return null;
    const result = [];
    for (let i = files.length - 1; i >= 0; i--) {
      const index = parent[i][pos];
      result[i] = index;
      if (index >= 0) pos -= Math.ceil((files[i].options[index].cost - reserves[i]) / step);
    }
    return result;
  }
  $("fit").onclick = () => {
    const result = refit(budget - data.header_cost);
    if (!result) {
      toast(t("No pack fits this limit. Try a larger budget.", "当前预算无法容纳文件，请增加预算。"));
      return;
    }
    result.forEach((n, i) => {
      included[i] = n >= 0;
      options[i] = Math.max(0, n);
    });
    if (!included[current]) current = included.indexOf(true);
    $("search").value = "";
    render();
    toast(t("Rebuilt for this budget", "已按预算重新选择"));
  };
  $("reset").onclick = () => {
    data.selection.forEach((s, i) => {
      included[i] = s >= 0;
      options[i] = Math.max(0, s);
    });
    $("budget").value = budget = data.budget;
    $("search").value = "";
    only = false;
    current = Math.max(0, included.indexOf(true));
    tab = "file";
    render();
    $("files").scrollTop = 0;
  };
  $("save").onclick = () => {
    const link = el("a");
    link.href = URL.createObjectURL(new Blob([prompt()], { type: "text/markdown;charset=utf-8" }));
    link.download = "review.pack.md";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 3000);
  };
  $("copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText(prompt());
      toast(t("Prompt copied", "已复制提示词"));
    } catch {
      tab = "prompt";
      preview();
      const range = document.createRange();
      range.selectNodeContents($("preview").querySelector("pre"));
      const selection = getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      toast(
        t("Press Ctrl/Cmd + C to copy the selected prompt.", "请按 Ctrl/Cmd + C 复制选中的提示词。"),
      );
    }
  };
  translate();
})();
