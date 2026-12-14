import assert from "node:assert/strict";
import { createServer } from "node:http";
import { spawn } from "node:child_process";
import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";
// Use a local API fixture for the independent relationship review screen.
const root = fileURLToPath(new URL("../../../../", import.meta.url));
const proposal = {
  id: "41111111-1111-4111-8111-111111111111",
  job_id: "41111111-1111-4111-8111-111111111112",
  topic_id: "41111111-1111-4111-8111-111111111113",
  related_topic_id: "41111111-1111-4111-8111-111111111114",
  topic_name: "Atlas",
  related_topic_name: "Orion",
  relation: "integrates_with",
  scope: "Windows builds with the optional connector enabled",
  explanation: "Atlas sends build results to Orion through its optional connector.",
  evidence_title: "Atlas connector documentation",
  evidence_quote: "Enable the optional Orion connector for Windows builds.",
  evidence_url: "https://example.org/atlas/connectors/orion",
  status: "pending",
  review_note: "Review needed. The cited source was temporarily unavailable.",
  created_at: "2026-12-12T07:30:00Z",
  created_by: { name: "Automatic research" },
  reviewed_at: null,
  reviewed_by: null,
  content_hash: "a".repeat(64),
  can_approve: true,
  approval_blocker: null,
};
const fixture = createServer(async (req, res) => {
  const path = new URL(req.url, "http://localhost").pathname;
  let body = {};
  if (path.endsWith("/auth/me"))
    body = {
      subject: "fixture",
      issuer: "https://identity.example",
      organization_id: "fixture",
      roles: ["superuser"],
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      csrf_token: "fixture",
    };
  else if (path.endsWith("/settings"))
    body = { appearance: { theme: "light" }, defaults: { refresh_seconds: 0 } };
  else if (path.endsWith("/notifications/config")) body = { enabled: false };
  else if (path.endsWith(`/topic-relationship-proposals/${proposal.id}`)) body = proposal;
  res.setHeader("content-type", "application/json");
  res.end(JSON.stringify(body));
});
await new Promise((resolve) => fixture.listen(0, "127.0.0.1", resolve));
const probe = createServer();
await new Promise((resolve) => probe.listen(0, "127.0.0.1", resolve));
const port = probe.address().port;
await new Promise((resolve) => probe.close(resolve));
const origin = `http://127.0.0.1:${port}`;
const env = Object.fromEntries(
  Object.entries(process.env).filter(([key]) => !key.startsWith("DEVFEED_")),
);
const app = spawn(
  process.execPath,
  [
    `${root}/node_modules/next/dist/bin/next`,
    "start",
    "--hostname",
    "127.0.0.1",
    "--port",
    String(port),
  ],
  {
    cwd: `${root}/apps/admin`,
    env: {
      ...env,
      DEVFEED_ADMIN_API_URL: `http://127.0.0.1:${fixture.address().port}`,
      DEVFEED_ADMIN_BASE_URL: origin,
      NEXT_TELEMETRY_DISABLED: "1",
    },
    stdio: "pipe",
  },
);
let logs = "";
app.stdout.on("data", (chunk) => (logs += chunk));
app.stderr.on("data", (chunk) => (logs += chunk));
let browser;
try {
  for (let i = 0; i < 100; i++) {
    try {
      await fetch(`${origin}/login`);
      break;
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
  }
  browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1280, height: 1000 } });
  await context.addCookies([{ name: "devfeed_admin_session", value: "fixture", url: origin }]);
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(`${origin}/taxonomy/relationships/proposals/${proposal.id}`);
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    for (const text of [
      `Applies to ${proposal.scope}`,
      proposal.review_note,
      proposal.evidence_quote,
    ]) {
      await page.getByText(text, { exact: true }).waitFor({ timeout: 12000 });
    }
    assert.equal(
      await page.getByRole("link", { name: proposal.evidence_title }).getAttribute("href"),
      proposal.evidence_url,
    );
    assert.ok(await page.getByRole("button", { name: "Approve relationship" }).isVisible());
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (process.env.DEVFEED_REVIEW_SCREENSHOTS) {
      await mkdir(process.env.DEVFEED_REVIEW_SCREENSHOTS, { recursive: true });
      await page.screenshot({
        path: `${process.env.DEVFEED_REVIEW_SCREENSHOTS}/devfeed-relationship-${width}.png`,
        fullPage: true,
      });
    }
  }
  assert.deepEqual(errors, []);
  console.log("Scoped relationship, source and review reason passed desktop and mobile checks.");
} catch (error) {
  console.error(logs);
  throw error;
} finally {
  await browser?.close();
  app.kill("SIGTERM");
  await new Promise((resolve) => fixture.close(resolve));
}
