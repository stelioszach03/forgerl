/* Real recordings only. No live route, model calls, or candidate execution. */
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const { alignLines } = require("../static/study-tools.js");

const root = path.join(__dirname, "..");
const read = (name) => fs.readFileSync(path.join(root, name), "utf8");
const pilot = "artifacts/forgebench/v0.3-pilot1/";
const benchmark = JSON.parse(read(pilot + "explorer/benchmark.json"));
const catalog = JSON.parse(read(pilot + "explorer/tasks.json"));
const subject = benchmark.walkthroughs.verification_miss;
const solved = benchmark.runs.find(
  (r) => r.task_id === subject.task_id && r.policy === "supervised_cost",
);
const base = "https://stelioszach.com/demos/forgerl/";
const prefix = "/demos/forgerl/api/forgebench/versions/v0.3-pilot1";
const direct = "?version=v0.3-pilot1&task=" + subject.task_id + "&run=" + subject.run_id;
const pair = direct + "&compare=" + solved.id;
const settle = async () => {
  for (let n = 0; n < 15; n++) await new Promise((resolve) => setImmediate(resolve));
};

async function page(t, query = "", intercept = () => {}) {
  const dom = new JSDOM(read("static/bench.html"), {
    url: base + query,
    runScripts: "outside-only",
    pretendToBeVisual: true,
  });
  const w = dom.window,
    d = w.document,
    $ = (id) => d.getElementById(id),
    requests = [],
    scroll = [];
  const change = (id) => $(id).dispatchEvent(new w.Event("change"));
  const url = () => new URL(w.location.href);
  t.after(() => {
    w.close();
    assert.ok(requests.length > 0);
    for (const [path, options] of requests) {
      assert.equal(options.method, "GET");
      assert.equal(options.credentials, "omit");
      assert.ok(
        path.startsWith(base + "api/forgebench/versions/v0.3-pilot1") ||
          path.startsWith(base + "verification.json"),
      );
    }
  });
  w.HTMLElement.prototype.scrollIntoView = function () {
    scroll.push([this.id, $("recorded-run").hidden, $("run-select").value]);
  };
  w.fetch = async (url, options) => {
    requests.push([url, options]);
    const route = new URL(url).pathname;
    const id = route.split("/").at(-1);
    const response = (body) => ({ ok: true, json: async () => body });
    if (route === prefix) return response(benchmark);
    if (route === prefix + "/tasks") return response(catalog);
    if (route.startsWith(prefix + "/tasks/")) return response(catalog.tasks.find((t) => t.id === id));
    if (route.startsWith(prefix + "/runs/")) {
      const run = JSON.parse(read(pilot + "study/runs/" + id + ".json"));
      await intercept(id, run);
      return response(run);
    }
    if (route === "/demos/forgerl/verification.json") {
      await intercept(id);
      return response(JSON.parse(read("static/verification.json")));
    }
    throw new Error("Unexpected URL");
  };
  w.eval(read("static/study-tools.js"));
  w.eval(read("static/bench.js"));
  await settle();
  return { $, d, w, change, url, requests, scroll };
}

test("restores legacy links after rendering the correct task, run and tab", async (t) => {
  const { $, d, scroll, w, url } = await page(t, direct + "#recorded-run");
  assert.deepEqual(scroll.at(-1), ["recorded-run", false, subject.run_id]);
  assert.equal(d.activeElement.id, "run-title");
  assert.equal($("tab-tests").getAttribute("aria-selected"), "true");
  $("tab-patch").click();
  assert.equal(url().searchParams.get("tab"), "patch");
  $("tab-patch").dispatchEvent(new w.KeyboardEvent("keydown", { key: "ArrowRight" }));
  assert.equal(url().searchParams.get("tab"), "tests");
  $("copy-run").click();
  await settle();
  assert.equal(d.querySelector("#run-link input").value, url().href);
  const task = d.querySelector(".task-option:not([aria-current=true])");
  task.click();
  await settle();
  assert.equal(url().hash, "#explorer");
  assert.equal(url().searchParams.get("task"), task.dataset.taskId);
  assert.ok(!url().searchParams.has("run"));
});

test("explicit valid tabs win over defaults and invalid ones are ignored", async (t) => {
  const valid = await page(t, direct + "&tab=metrics#recorded-run");
  assert.equal(valid.$("panel-metrics").hidden, false);
  const invalid = await page(t, direct + "&tab=unknown#recorded-run");
  assert.equal(invalid.$("panel-trajectory").hidden, false);
});

test("opens two actual recordings for one task and preserves source state on reload", async (t) => {
  const { $, url, change, d } = await page(t);
  $("compare-example").click();
  await settle();
  assert.equal($("pair-task").options.length, 27);
  assert.equal($("pair-a").options.length, 6);
  assert.equal($("pair-a").value, subject.run_id);
  assert.equal($("pair-b").value, solved.id);
  assert.ok([...$("pair-b").options].find((o) => o.value === subject.run_id).disabled);
  assert.equal($("pair-file").value, "service.py");
  const text = $("pair-metrics").textContent;
  for (const fragment of [
    "5 / 6",
    "6 / 6",
    "$0.000125",
    "$0.000108",
    "14.0 s",
    "13.8 s",
    "verify",
    "escalate",
  ])
    assert.ok(text.includes(fragment), fragment);
  assert.match(d.querySelector(".key-change .side-a").textContent, /isinstance/);
  assert.match(d.querySelector(".key-change .side-b").textContent, /type\(maximum\)/);
  assert.match($("pair-change").textContent, /cannot explain/);
  const links = d.querySelectorAll("#pair-metrics a");
  assert.equal(links[0].href, base + direct + "&tab=tests#recorded-run");
  assert.equal(new URL(links[1].href).searchParams.get("run"), solved.id);
  $("pair-file").value = "normalization.py";
  change("pair-file");
  $("pair-context").click();
  $("copy-pair").click();
  await settle();
  assert.equal(d.querySelector("#pair-link input").value, url().href);
  const restored = await page(t, url().search + url().hash);
  assert.equal(restored.$("pair-file").value, "normalization.py");
  assert.equal(restored.$("pair-context").checked, true);
  assert.equal(restored.d.activeElement.id, "pair-title");
  restored.$("close-pair").click();
  assert.equal(restored.$("compare-runs").hidden, true);
  assert.ok(!restored.url().searchParams.has("compare"));
});

test("only accepts two catalog policies on the same task and seed", async (t) => {
  const other = benchmark.runs.find((r) => r.task_id !== subject.task_id);
  for (const bad of [other.id, subject.run_id, "..%2Foutside"]) {
    const { $, requests } = await page(t, direct + "&compare=" + bad + "#compare-runs");
    assert.equal($("pair-result").hidden, true);
    assert.match($("pair-status").textContent, /unavailable/);
    const runs = requests.filter(([url]) => url.includes("/runs/"));
    assert.equal(runs.length, 1);
    assert.ok(runs[0][0].endsWith(subject.run_id));
  }
});

test("refuses mismatched API results, supports retry and renders source only as text", async (t) => {
  let invalid = true;
  const { $, d } = await page(t, pair + "#compare-runs", (id, run) => {
    if (id !== solved.id) return;
    if (invalid) run.seed++;
    else run.final_files["service.py"] = "<i id='recorded-html'>recording</i>";
  });
  assert.equal($("pair-result").hidden, true);
  assert.equal($("retry-pair").hidden, false);
  invalid = false;
  $("retry-pair").click();
  await settle();
  assert.equal($("pair-result").hidden, false);
  assert.match($("pair-code").textContent, /recorded-html/);
  assert.equal(d.getElementById("recorded-html"), null);
});

test("an old response cannot overwrite a later policy choice or re-open a closed comparison", async (t) => {
  let release;
  const waiting = new Promise((resolve) => {
    release = resolve;
  });
  const { $, change, url } = await page(t, pair + "#compare-runs", (id) =>
    id === solved.id ? waiting : undefined,
  );
  assert.equal($("pair-result").hidden, true);
  const candidate = [...$("pair-b").options].find((o) => !o.disabled && o.value !== solved.id);
  $("pair-b").value = candidate.value;
  change("pair-b");
  await settle();
  assert.equal($("pair-result").hidden, false);
  assert.equal(url().searchParams.get("compare"), candidate.value);
  $("pair-b").value = solved.id;
  change("pair-b");
  $("close-pair").click();
  release();
  await settle();
  assert.equal($("compare-runs").hidden, true);
  assert.equal($("pair-result").hidden, true);
  assert.equal(url().hash, "#comparison");
});

test("the follow-up separates matched pairs from final-green review eligibility", async (t) => {
  const { $, change, scroll } = await page(t, "#verification-study");
  assert.equal(scroll.at(-1)[0], "verification-study");
  assert.equal($("audit-result").hidden, false);
  assert.equal($("audit-policy").options.length, 7);
  assert.match($("audit-score").textContent, /372 \/ 432.*372 \/ 432/);
  assert.match($("audit-families").textContent, /30 \/ 71.*28 \/ 70/);
  $("audit-policy").value = "adaptive";
  change("audit-policy");
  assert.match($("audit-score").textContent, /63 \/ 72.*65 \/ 72/);
  for (const [rule, n, hits] of [
    ["all", 428, 58],
    ["none", 0, 0],
    ["siblings", 213, 58],
    ["same", 165, 47],
  ]) {
    $("review-rule").value = rule;
    change("review-rule");
    const values = [...$("review-result").querySelectorAll("dd")].map((item) => item.textContent);
    assert.deepEqual(values, [n + " / 428", hits + " / 58", String(n - hits), String(58 - hits)]);
  }
});

test("the inspector can still open recorded runs if aggregate data fail", async (t) => {
  const { $ } = await page(t, direct + "#recorded-run", (id) => {
    if (id === "verification.json") throw Error("offline");
  });
  assert.equal($("audit-error").hidden, false);
  assert.equal($("audit-result").hidden, true);
  assert.equal($("panel-tests").hidden, false);
  assert.equal($("compare-selected").hidden, false);
});

test("line alignment handles gaps, deletions, changed guard clauses and large files", () => {
  assert.deepEqual(alignLines("", ""), []);
  assert.equal(alignLines("a\r\nb\r\n", "a\nb").filter((r) => !r.equal).length, 0);
  assert.deepEqual(
    alignLines("a\nz", "a\nx\ny\nz").map((r) => r.a?.number),
    [1, undefined, undefined, 2],
  );
  assert.equal(alignLines("a\nb", "")[1].b, null);
  const g = alignLines("a\nb\nif not isinstance(maximum, int):", "if type(maximum) is not int:");
  assert.equal(g.at(-1).equal, false);
  assert.equal(g.at(-1).a.number, 3);
  assert.equal(g.at(-1).b.number, 1);
  assert.equal(alignLines("x\n".repeat(3000), "z").length, 3000);
});

test("history restores a discarded comparison and the requested recording tab", async (t) => {
  const { $, d, w, change, url } = await page(t, pair + "&file=service.py#compare-runs");
  const revisit = async (target) => {
    w.history.replaceState({}, "", target);
    w.dispatchEvent(new w.PopStateEvent("popstate"));
    await new Promise(resolve => w.requestAnimationFrame(resolve));
    await settle();
  };
  $("pair-file").value = "normalization.py";
  change("pair-file");
  $("pair-context").click();
  const saved = url().href;
  d.querySelector(".task-option:not([aria-current=true])").click();
  await settle();
  assert.ok($("compare-runs").hidden);
  await revisit(saved);
  assert.equal($("pair-result").hidden, false);
  assert.equal($("pair-file").value, "normalization.py");
  assert.equal($("pair-context").checked, true);
  assert.equal(d.activeElement.id, "pair-title");
  await revisit(direct + "&tab=tests#recorded-run");
  assert.equal($("run-select").value, subject.run_id);
  assert.equal($("panel-tests").hidden, false);
  assert.equal(d.activeElement.id, "run-title");
});

test("the workspace keeps its study picker above the explorer on history navigation", async (t) => {
  const { d, w } = await page(t, direct + "#recorded-run");
  const reveals = [], tops = [];
  d.body.dataset.desk = "repairs";
  d.addEventListener("forge:reveal", event => reveals.push(event.detail.target));
  w.scrollTo = options => tops.push(options.top);
  w.history.replaceState({}, "", "?version=v0.3-pilot1#explorer");
  w.dispatchEvent(new w.PopStateEvent("popstate"));
  await new Promise(resolve => w.requestAnimationFrame(resolve));
  assert.equal(reveals.at(-1), "explorer");
  assert.equal(tops.at(-1), 0);
});
