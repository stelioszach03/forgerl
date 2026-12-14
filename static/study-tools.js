/* Read-only comparisons and aggregate audit. Never execute recorded source. */
(() => {
  "use strict";

  // Align exact common lines with a longest common subsequence. A changed block
  // pairs deletions and additions in order. Cap work on unusually long files.
  // Keep alternative implementations of this guard on the same line, even
  // when the two submissions have different amounts of surrounding prose.
  const checksMaximum = (line) =>
    /^\s*if\s+.*(?:isinstance\(maximum,\s*int\)|type\(maximum\)\s+is\s+not\s+int)/.test(line);
  function alignLines(a, b) {
    const lines = (source) =>
      source ? source.replace(/\r\n/g, "\n").replace(/\n$/, "").split("\n") : [];
    const left = lines(a),
      right = lines(b),
      rows = [];
    const add = (i, j, equal) =>
      rows.push({
        a: i === null ? null : { number: i + 1, line: left[i] },
        b: j === null ? null : { number: j + 1, line: right[j] },
        equal,
      });
    if ((left.length + 1) * (right.length + 1) > 250000 || left.length + right.length > 2000) {
      for (let n = 0; n < Math.max(left.length, right.length); n++)
        add(n < left.length ? n : null, n < right.length ? n : null, left[n] === right[n]);
      return rows;
    }
    const anchored = (i, j) =>
      left[i] === right[j] || (checksMaximum(left[i]) && checksMaximum(right[j]));
    const lengths = Array.from({ length: left.length + 1 }, () => new Uint16Array(right.length + 1));
    for (let i = left.length - 1; i >= 0; i--)
      for (let j = right.length - 1; j >= 0; j--)
        lengths[i][j] = anchored(i, j)
          ? 1 + lengths[i + 1][j + 1]
          : Math.max(lengths[i + 1][j], lengths[i][j + 1]);
    let i = 0,
      j = 0;
    while (i < left.length || j < right.length) {
      if (i < left.length && j < right.length && anchored(i, j)) {
        add(i, j, left[i] === right[j]);
        i++;
        j++;
        continue;
      }
      const p = i,
        q = j;
      while (i < left.length || j < right.length) {
        if (j === right.length) i++;
        else if (i === left.length) j++;
        else if (anchored(i, j)) break;
        else if (lengths[i + 1][j] >= lengths[i][j + 1]) i++;
        else j++;
      }
      for (let n = 0; n < Math.max(i - p, j - q); n++)
        add(p + n < i ? p + n : null, q + n < j ? q + n : null, false);
    }
    return rows;
  }

  function mount({
    state,
    base,
    request,
    node,
    policyName,
    stateOf,
    ratio,
    duration,
    money,
    validId,
    list,
    goTo,
  }) {
    const $ = (id) => document.getElementById(id);
    const on = (id, event, callback) => $(id).addEventListener(event, callback);
    const groups = new Map();
    const briefs = {
      strong_only: "Strong only",
      cheap_only: "Cheap only",
      escalate_on_failure: "Escalate",
      static_router: "Hand-written",
      adaptive: "Fitted-Q",
      supervised_cost: "Supervised",
    };
    const shortName = (id) =>
      state.version === "v0.2" && id === "adaptive" ? "Adaptive" : briefs[id] || policyName(id);
    let ticket = 0,
      pair = [],
      returnToRun = false;
    const keyFor = (r) => [r.task_id, r.study_seed ?? r.seed, r.split].join("/");
    const byId = (id) => list(state.benchmark?.runs).find((r) => r.id === id);
    const peers = (run) => run && groups.get(keyFor(run));
    const example = () => byId(state.benchmark?.walkthroughs?.verification_miss?.run_id);
    const choosePeer = (group, a) =>
      group.find((r) => r.id !== a.id && r.policy === "supervised_cost") ||
      group.find((r) => r.id !== a.id && r.policy === "adaptive") ||
      group.find((r) => r.policy !== a.policy);

    $("copy-run").hidden = false;
    async function copy(url, target) {
      const note = $(target);
      note.hidden = false;
      note.replaceChildren();
      try {
        await navigator.clipboard.writeText(url.href);
        note.textContent = "Link copied.";
      } catch {
        const field = node("input");
        field.type = "text";
        field.readOnly = true;
        field.value = url.href;
        field.setAttribute("aria-label", "Link to copy");
        note.append(node("span", "Copy this link"), field);
        field.focus();
        field.select();
      }
    }

    function address(row, panel) {
      const link = new URL(location.pathname, location.origin);
      link.searchParams.set("version", state.version);
      link.searchParams.set("task", row.task_id);
      link.searchParams.set("run", row.id);
      if (panel) link.searchParams.set("tab", panel);
      link.hash = "recorded-run";
      return link;
    }

    function pairLink() {
      const link = address(pair[0]);
      link.searchParams.set("compare", pair[1].id);
      const name = $("pair-file").value;
      if (name) link.searchParams.set("file", name);
      if ($("pair-context").checked) link.searchParams.set("context", "1");
      link.hash = "compare-runs";
      return link;
    }

    function resetComparison() {
      ++ticket;
      pair = [];
      $("compare-runs").hidden = true;
      $("pair-result").hidden = true;
      $("pair-link").hidden = true;
      $("retry-pair").hidden = true;
      $("pair-code").replaceChildren();
      $("pair-file").replaceChildren();
      $("pair-metrics").replaceChildren();
    }

    function reset() {
      resetComparison();
      groups.clear();
      $("compare-example").hidden = true;
      $("compare-selected").hidden = true;
    }

    function catalogReady() {
      const candidates = new Map();
      for (const row of list(state.benchmark?.runs)) {
        const seed = row.study_seed ?? row.seed;
        if (
          !validId(row.id) ||
          !validId(row.task_id) ||
          !Number.isInteger(seed) ||
          row.phase === "train" ||
          row.split === "train"
        )
          continue;
        const key = keyFor(row);
        if (!candidates.has(key)) candidates.set(key, []);
        candidates.get(key).push(row);
      }
      for (const [key, group] of candidates) {
        if (group.length >= 2 && new Set(group.map((r) => r.policy)).size === group.length)
          groups.set(key, group);
      }
      $("pair-task").replaceChildren(
        ...[...groups].map(
          ([key, [r]]) =>
            new Option(
              (state.version === "v0.2" ? "Seed " + (r.study_seed ?? r.seed) + " · " : "") +
                (r.task_title || r.task_id),
              key,
            ),
        ),
      );
      $("compare-example").hidden = !peers(example());
    }

    function runReady(id) {
      $("compare-selected").hidden = !peers(byId(id));
    }

    function addRow(label, values, format) {
      const tr = node("tr");
      const heading = node("th", label);
      heading.scope = "row";
      tr.append(heading);
      for (const [i, value] of values.entries()) {
        const td = node("td");
        const rendered = format(value, i);
        if (typeof rendered === "string") td.textContent = rendered;
        else td.append(rendered);
        tr.append(td);
      }
      $("pair-metrics").append(tr);
    }

    function decisions(run) {
      const el = node("span", null, "pair-decisions");
      const rows = list(run.events).filter(
        (e) => e.kind === "decision" && typeof e.data?.action === "string",
      );
      if (!rows.length) return "Unavailable";
      el.textContent = rows.map((e) => e.data.action.replaceAll("_", " ")).join(" → ");
      const first = rows[0].data.selection_source;
      const source = {
        learned_q: "Fitted-Q",
        learned_supervised_cost: "Supervised return",
        heuristic_fallback: "Heuristic fallback",
        hand_written: "Hand-written",
      }[first];
      if (first)
        el.append(node("small", "First choice · " + (source || String(first).replaceAll("_", " "))));
      return el;
    }

    function renderPair() {
      $("pair-metrics").replaceChildren();
      for (const [i, tag] of ["a", "b"].entries())
        $("pair-name-" + tag).textContent = tag.toUpperCase() + " · " + policyName(pair[i].policy);
      addRow("Result", pair, (r) => node("strong", stateOf(r).label, r.solved ? "ok" : "miss"));
      const checks = [
        ["Visible", "public"],
        ["Hidden", "heldout"],
      ];
      if (state.version === "v0.3-pilot1") checks.splice(1, 0, ["Verify", "verification"]);
      for (const [name, prefix] of checks)
        addRow(name, pair, (r) => {
          const pass = r[prefix + "_passed"],
            total = r[prefix + "_total"];
          if (!Number.isInteger(pass) || !Number.isInteger(total) || total <= 0) return "Ungraded";
          return node("span", ratio(pass, total), pass === total ? "ok" : "miss");
        });
      addRow("Cost", pair, (r) => money(r.cost_usd));
      addRow("Latency", pair, (r) => duration(r.elapsed_s));
      addRow(
        "Model",
        pair,
        (r) =>
          list(r.model_ids || r.models)
            .map((m) => String(m?.model || m?.id || m).replace(/^openai\//, ""))
            .join(" → ") || "Unavailable",
      );
      addRow("Decisions", pair, decisions);
      addRow("Recording", pair, (r, i) => {
        const label = "Open " + (i ? "B" : "A");
        const a = node("a", label);
        const arrow = node("span", " →");
        arrow.setAttribute("aria-hidden", "true");
        a.append(arrow);
        a.href = address(r, "tests").href;
        a.setAttribute("aria-label", label + ", " + policyName(r.policy) + " tests and trace");
        return a;
      });
      const same = pair.every(
        (r) =>
          r.public_total > 0 &&
          r.public_passed === r.public_total &&
          r.verification_total > 0 &&
          r.verification_passed === r.verification_total,
      );
      const split = pair[0].solved !== pair[1].solved && pair.every((r) => r.heldout_total > 0);
      $("pair-status").textContent =
        same && split
          ? "Both passed every public check. Only " +
            (pair[0].solved ? "A" : "B") +
            " passed all hidden tests."
          : "Same task, study and requested seed. Results describe two recorded runs.";
      $("pair-note").textContent =
        "Costs include any reserved charges. Each run used its own recorded model calls. The hidden grader ran after routing stopped.";
    }

    function renderSource() {
      const file = $("pair-file").value;
      const pre = $("pair-code"),
        title = $("pair-code-title"),
        note = $("pair-change");
      pre.replaceChildren();
      pre.scrollTop = 0;
      note.textContent = "";
      title.replaceChildren(
        ...pair.map((r, i) => node("span", (i ? "B" : "A") + " · " + policyName(r.policy))),
      );
      const [a, b] = pair.map((r) =>
        Object.hasOwn(r.final_files ?? {}, file) ? r.final_files[file] : null,
      );
      const lines = alignLines(typeof a === "string" ? a : "", typeof b === "string" ? b : "");
      const diff = lines.filter((row) => !row.equal);
      const display = $("pair-context").checked ? lines : diff;
      if (!file || a === null || b === null) {
        note.textContent =
          "One or both recordings have no final source for this file. Missing code is left blank.";
      } else if (
        file === "service.py" &&
        pair.some((r) => r.id === example()?.id) &&
        pair.some((r) => r.policy === "supervised_cost")
      ) {
        const aLoose = pair[0].id === example()?.id;
        note.textContent =
          "Look at the check on maximum. " +
          (aLoose ? "A" : "B") +
          " accepts Boolean values as integers. " +
          (aLoose ? "B" : "A") +
          " requires the exact int type. The hidden inputs are withheld, so this contrast alone cannot explain the failed test.";
      } else {
        note.textContent =
          "Numbers refer to each final file. Open either recording for the original patch and full sequence of decisions.";
      }
      if (!display.length)
        pre.append(
          node(
            "p",
            file ? "No changed lines in this file." : "No final source recorded.",
            "empty-copy",
          ),
        );
      const frag = document.createDocumentFragment();
      for (const row of display) {
        const item = node("div", null, row.equal ? "line-pair unchanged" : "line-pair");
        if (!row.equal && checksMaximum(row.a?.line) && checksMaximum(row.b?.line))
          item.classList.add("key-change");
        for (const key of ["a", "b"]) {
          const entry = row[key];
          const line = node("div", null, "side-" + key);
          if (entry) {
            const label = node("span", key.toUpperCase() + " " + entry.number);
            line.append(label, node("code", entry.line || " "));
          } else line.setAttribute("aria-hidden", "true");
          item.append(line);
        }
        frag.append(item);
      }
      pre.append(frag);
      const focus = pre.querySelector(".key-change");
      if (focus && !$("pair-context").checked) {
        requestAnimationFrame(() => {
          if (!focus.isConnected || $("pair-context").checked) return;
          pre.scrollTop = Math.max(
            0,
            focus.getBoundingClientRect().top - pre.getBoundingClientRect().top + pre.scrollTop - 25,
          );
        });
      }
      $("pair-link").hidden = true;
      history.replaceState({}, "", pairLink());
    }

    async function loadPair(a, b, options = {}) {
      const group = peers(a);
      const id = ++ticket;
      pair = [];
      $("copy-pair").disabled = true;
      $("pair-result").hidden = true;
      $("pair-link").hidden = true;
      $("retry-pair").hidden = true;
      $("compare-runs").hidden = false;
      if (options.jump) goTo("compare-runs", "pair-title");
      if (!group || !b || !group.includes(b) || a.id === b.id) {
        $("pair-status").textContent =
          "That pair is unavailable. Choose another task or compare two recordings from the same seed.";
        $("pair-task").value = "";
        $("pair-a").replaceChildren();
        $("pair-b").replaceChildren();
        return;
      }
      $("pair-task").value = keyFor(a);
      $("pair-task-caption").textContent =
        "Task · " +
        (a.split === "external" ? "source-derived" : a.split) +
        " · seed " +
        (a.study_seed ?? a.seed);
      for (const [i, suffix] of ["a", "b"].entries()) {
        const select = $("pair-" + suffix);
        select.replaceChildren(...group.map((r) => new Option(shortName(r.policy), r.id)));
        select.value = i ? b.id : a.id;
        for (const item of select.options) item.disabled = item.value === (i ? a : b).id;
      }
      $("pair-status").textContent = "Loading the two recordings…";
      const fetchRun = (row) =>
        state.run?.id === row.id ? state.run : request("/runs/" + encodeURIComponent(row.id));
      try {
        const results = await Promise.all([fetchRun(a), fetchRun(b)]);
        if (id !== ticket) return;
        if (
          !results.every(
            (run, i) =>
              run?.id === [a, b][i].id && run.policy === [a, b][i].policy && keyFor(run) === keyFor(a),
          )
        )
          throw new Error("Mismatched recording");
        pair = results;
        renderPair();
        const files = pair.map((r) => r.final_files ?? {});
        const names = [...new Set(files.flatMap(Object.keys))].sort();
        const different = names.filter((k) => files[0][k] !== files[1][k]);
        const selector = $("pair-file");
        selector.replaceChildren(
          ...names.map((k) => new Option(k + (different.includes(k) ? "" : " · identical"), k)),
        );
        selector.disabled = !names.length;
        selector.value = names.includes(options.file)
          ? options.file
          : different.includes("service.py")
            ? "service.py"
            : different[0] || names[0] || "";
        $("pair-context").checked = options.context ?? !different.length;
        renderSource();
        $("pair-result").hidden = false;
        $("copy-pair").disabled = false;
      } catch {
        if (id !== ticket) return;
        pair = [];
        $("pair-status").textContent =
          "These recordings could not be compared. The study results and other runs remain available.";
        $("retry-pair").hidden = false;
      }
    }

    function openPair(first, fromRun) {
      const group = peers(first);
      if (!group) return;
      returnToRun = fromRun;
      loadPair(first, choosePeer(group, first), { jump: true });
    }

    function restore(url) {
      const q = url.searchParams;
      const a = byId(q.get("run")),
        b = byId(q.get("compare"));
      returnToRun = false;
      loadPair(a?.task_id === q.get("task") ? a : null, b, {
        jump: true,
        file: q.get("file"),
        context: q.get("context") === "1",
      });
    }

    on("compare-example", "click", () => openPair(example(), false));
    on("compare-selected", "click", () => openPair(byId($("run-select").value), true));
    on("pair-task", "change", () => {
      const group = groups.get($("pair-task").value);
      if (!group) return;
      const a =
        group.find((r) => r.policy === pair[0]?.policy) ||
        group.find((r) => r.policy === "adaptive") ||
        group[0];
      const b =
        group.find((r) => r.policy === pair[1]?.policy && r.id !== a.id) || choosePeer(group, a);
      loadPair(a, b);
    });
    for (const id of ["pair-a", "pair-b", "retry-pair"])
      on(id, id === "retry-pair" ? "click" : "change", () =>
        loadPair(byId($("pair-a").value), byId($("pair-b").value)),
      );
    for (const id of ["pair-file", "pair-context"])
      on(id, "change", () => {
        if (pair.length) renderSource();
      });
    on("copy-pair", "click", () => {
      if (pair.length) copy(pairLink(), "pair-link");
    });
    on("close-pair", "click", () => {
      resetComparison();
      const target = returnToRun && state.run;
      history.replaceState(
        {},
        "",
        target ? address(state.run, state.panel) : "?version=" + state.version + "#comparison",
      );
      if (target) goTo("recorded-run", "run-title");
      else goTo("comparison", $("compare-example").hidden ? "page-title" : "compare-example");
    });

    function scoreAudit(d) {
      const sample = d.paired[$("audit-policy").value];
      const container = $("audit-score");
      container.replaceChildren();
      for (const [field, name] of [
        ["off_solved", "Solved · Verify off"],
        ["on_solved", "Solved · Verify on"],
      ]) {
        const item = node("div");
        item.append(node("span", name), node("strong", sample[field] + " / " + sample.n));
        container.append(item);
      }
      $("audit-delta").textContent =
        sample.gain +
        " solved only with verification. " +
        sample.loss +
        " solved only without it. " +
        sample.unchanged +
        " pairs had the same outcome.";
    }

    function reviewAudit(d) {
      const name = $("review-rule").value;
      const all = name === "all";
      const stats = d.rules[name] || {
        flagged: all ? d.eligible : 0,
        misses_flagged: all ? d.misses : 0,
        passing_flagged: all ? d.eligible - d.misses : 0,
        misses_left: all ? 0 : d.misses,
      };
      const text =
        name === "siblings"
          ? "Flag the task if either of the other two variants in its family had a pilot miss."
          : name === "same"
            ? "Flag only tasks that had already passed public checks and failed hidden grading in the pilot."
            : all
              ? "Flag every eligible candidate, regardless of earlier outcomes."
              : "Accept every public pass without additional review.";
      const root = $("review-result");
      root.replaceChildren(node("p", text));
      const items = node("dl");
      for (const [key, value] of [
        ["Sent for review", stats.flagged + " / " + d.eligible],
        ["Misses flagged", stats.misses_flagged + " / " + d.misses],
        ["Passing runs flagged", stats.passing_flagged],
        ["Misses left", stats.misses_left],
      ]) {
        const row = node("div");
        row.append(node("dt", key), node("dd", value));
        items.append(row);
      }
      root.append(items);
      if (typeof stats.random_expected_misses_flagged === "number") {
        root.append(
          node(
            "p",
            "Reviewing the same number of randomly selected runs would flag " +
              stats.random_expected_misses_flagged.toFixed(1) +
              " of the " +
              d.misses +
              " misses on average.",
          ),
        );
      }
    }

    async function loadAudit() {
      try {
        const response = await fetch(new URL("verification.json?v=review1", base).href, {
          method: "GET",
          credentials: "omit",
        });
        if (!response.ok) throw new Error("Unavailable");
        const d = await response.json();
        if (d.schema !== "forgebench-verification-review-v1") throw new Error("Wrong audit");
        const picker = $("audit-policy");
        for (const id of Object.keys(d.paired))
          if (id !== "all") {
            const name =
              { adaptive: "Fitted-Q transfer", supervised_cost: "Supervised return" }[id] ||
              policyName(id);
            picker.append(new Option(name, id));
          }
        picker.disabled = false;
        $("audit-scope").textContent =
          "Of " +
          d.eligible +
          " final candidates with passing public checks and a known grade, " +
          d.misses +
          " failed hidden tests. Two provider errors and two missing final comparisons are excluded here.";
        const families = $("audit-families");
        for (const group of [...d.groups].sort((a, b) => b.misses - a.misses)) {
          const row = node("div");
          const meter = node("meter");
          meter.min = 0;
          meter.max = group.n;
          meter.value = group.misses;
          meter.setAttribute("aria-hidden", "true");
          row.append(
            node("span", group.family.replaceAll("_", " ")),
            meter,
            node("strong", group.misses + " / " + group.n),
          );
          families.append(row);
        }
        scoreAudit(d);
        reviewAudit(d);
        picker.addEventListener("change", () => scoreAudit(d));
        on("review-rule", "change", () => reviewAudit(d));
        $("audit-result").hidden = false;
      } catch {
        $("audit-error").textContent =
          "The interactive analysis is unavailable. Open the recorded report below.";
        $("audit-error").hidden = false;
      }
    }
    loadAudit();
    return { catalogReady, runReady, copy, restore, resetComparison, reset };
  }

  if (typeof module !== "undefined" && module.exports) module.exports = { alignLines };
  if (typeof window !== "undefined") window.ForgeStudy = mount;
})();
