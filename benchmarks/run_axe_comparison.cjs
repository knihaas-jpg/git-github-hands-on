const fs = require("node:fs");
const path = require("node:path");
const { spawn, spawnSync } = require("node:child_process");
const { randomUUID } = require("node:crypto");
const { chromium } = require("playwright");
const fixtures = require("./fixtures.cjs");

const root = path.resolve(__dirname, "..");
const python = process.env.PYTHON || "python";
const port = Number(process.env.AXE_BENCHMARK_PORT || 8765);
const baseUrl = `http://127.0.0.1:${port}`;
const resultPath = path.join(__dirname, "axe-comparison-results.json");
const comparableRules = [
  { scanner: "img-alt-missing", axe: "image-alt" },
  { scanner: "link-empty", axe: "link-name" },
];
const axeTags = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

function runPython(args) {
  const result = spawnSync(python, args, { cwd: root, encoding: "utf8" });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error(`python ${args.join(" ")} failed:\n${result.stderr || result.stdout}`);
  }
}

async function waitForServer(server) {
  for (let attempt = 0; attempt < 100; attempt += 1) {
    if (server.exitCode !== null) throw new Error("Django server exited before becoming ready.");
    try {
      const response = await fetch(baseUrl);
      if (response.ok) return;
    } catch {
      await new Promise(resolve => setTimeout(resolve, 200));
    }
  }
  throw new Error("Django server did not become ready within 20 seconds.");
}

function emptyMetrics() {
  return { true_positive: 0, false_positive: 0, false_negative: 0, true_negative: 0 };
}

function addComparison(metrics, scannerFound, axeFound) {
  if (scannerFound && axeFound) metrics.true_positive += 1;
  else if (scannerFound) metrics.false_positive += 1;
  else if (axeFound) metrics.false_negative += 1;
  else metrics.true_negative += 1;
}

function finishMetrics(metrics) {
  const { true_positive: tp, false_positive: fp, false_negative: fn, true_negative: tn } = metrics;
  return {
    ...metrics,
    precision: tp + fp ? Number((tp / (tp + fp)).toFixed(4)) : null,
    recall: tp + fn ? Number((tp / (tp + fn)).toFixed(4)) : null,
    agreement: Number(((tp + tn) / (tp + fp + fn + tn)).toFixed(4)),
  };
}

async function main() {
  if (fixtures.length < 30 || fixtures.length > 50) {
    throw new Error(`Expected 30-50 page fixtures; found ${fixtures.length}.`);
  }
  runPython(["manage.py", "migrate", "--noinput"]);

  const server = spawn(python, ["manage.py", "runserver", `127.0.0.1:${port}`, "--noreload"], {
    cwd: root,
    stdio: "ignore",
  });
  let browser;
  let accountCreated = false;
  const email = `axe-benchmark-${randomUUID()}@example.invalid`;
  const password = `Axe-Benchmark-${randomUUID()}!`;

  try {
    await waitForServer(server);
    browser = await chromium.launch({ headless: true });
    const page = await browser.newPage();
    await page.goto(baseUrl);
    const registration = await page.evaluate(async ({ email, password }) => {
      const csrf = document.cookie.split("; ").find(item => item.startsWith("csrftoken="))?.split("=")[1] || "";
      const response = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": decodeURIComponent(csrf) },
        body: JSON.stringify({ email, password }),
      });
      return { status: response.status, body: await response.json() };
    }, { email, password });
    if (registration.status !== 201) {
      throw new Error(`Could not create benchmark editor: ${registration.body.error || registration.status}`);
    }
    accountCreated = true;

    const metrics = Object.fromEntries(comparableRules.map(rule => [rule.scanner, emptyMetrics()]));
    const pages = [];
    for (const fixture of fixtures) {
      await page.setContent(fixture.html);
      await page.addScriptTag({ path: require.resolve("axe-core") });
      const axeResult = await page.evaluate(async tags => {
        const result = await axe.run(document, { runOnly: { type: "tag", values: tags } });
        return {
          ruleIds: result.violations.map(item => item.id),
          nodesByRule: Object.fromEntries(result.violations.map(item => [item.id, item.nodes.length])),
        };
      }, axeTags);
      const scannerResult = await page.evaluate(async html => {
        const csrf = document.cookie.split("; ").find(item => item.startsWith("csrftoken="))?.split("=")[1] || "";
        const response = await fetch("/api/audit/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRFToken": decodeURIComponent(csrf) },
          body: JSON.stringify({ html }),
        });
        return { status: response.status, body: await response.json() };
      }, fixture.html);
      if (scannerResult.status !== 200) {
        throw new Error(`${fixture.id}: scanner preview failed: ${scannerResult.body.error || scannerResult.status}`);
      }

      const scannerRuleIds = scannerResult.body.findings.map(item => item.rule_id);
      for (const rule of comparableRules) {
        addComparison(
          metrics[rule.scanner],
          scannerRuleIds.includes(rule.scanner),
          axeResult.ruleIds.includes(rule.axe),
        );
      }
      pages.push({
        id: fixture.id,
        case: { image: fixture.image, link: fixture.link, heading: fixture.heading },
        scanner_findings: scannerRuleIds,
        axe_violations: axeResult.ruleIds,
        axe_nodes_by_rule: axeResult.nodesByRule,
      });
    }

    const report = {
      generated_at: new Date().toISOString(),
      axe_core_version: require("axe-core").version,
      fixture_count: fixtures.length,
      comparable_rules: comparableRules.map(rule => ({
        scanner_rule: rule.scanner,
        axe_rule: rule.axe,
        metrics: finishMetrics(metrics[rule.scanner]),
      })),
      scope: "Comparison is limited to missing image alt and unnamed-link checks. Review-only heuristic rules are not equivalent to axe-core violations.",
      limitations: [
        "The fixtures are synthetic and do not represent the diversity of production websites.",
        "axe-core and this scanner detect different rule scopes; metrics apply only to the explicitly mapped rules.",
        "Axe results are an automated reference, not ground truth or WCAG certification.",
      ],
      pages,
    };
    fs.writeFileSync(resultPath, `${JSON.stringify(report, null, 2)}\n`, "utf8");
    console.log(JSON.stringify({
      result: path.relative(root, resultPath),
      fixture_count: report.fixture_count,
      comparable_rules: report.comparable_rules,
    }, null, 2));
  } finally {
    if (browser) await browser.close();
    if (server.exitCode === null) {
      server.kill();
      await new Promise(resolve => server.once("exit", resolve));
    }
    if (accountCreated) {
      runPython([
        "manage.py",
        "shell",
        "-c",
        `from django.contrib.auth.models import User; User.objects.filter(username='${email}').delete()`,
      ]);
    }
  }
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
