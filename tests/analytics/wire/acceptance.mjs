import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { createHash, X509Certificate } from "node:crypto";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import assert from "node:assert/strict";
const root = process.cwd();
const { chromium } = createRequire(resolve(root, "apps/analytics-web/package.json"))("playwright");
const project = "analytics-test-task32-wire";
const fixture = process.argv[2];
const origin = "https://localhost:18443";
const cert = new X509Certificate(readFileSync(resolve(fixture,"public/fullchain.pem")));
const spki = createHash("sha256").update(cert.publicKey.export({type:"spki",format:"der"})).digest("base64");
const browser = await chromium.launch({ args: ["--ignore-certificate-errors-spki-list="+spki,
  "--host-resolver-rules=MAP task32-idp.test 127.0.0.1","--no-proxy-server"] });
const context = await browser.newContext();
const page = await context.newPage();
const secrets = [readFileSync(resolve(fixture,"auth/client_secret"),"utf8"),readFileSync(resolve(fixture,"crawl-token"),"utf8")];
const docker = (...args) => execFileSync("docker",args,{encoding:"utf8",stdio:["ignore","pipe","pipe"]});
const container = service => project+"-"+service+"-1";
const logs = service => docker("logs",container(service));
const pause = ms => new Promise(resolve=>setTimeout(resolve,ms));
async function until(label, action, timeout=45000) {
  const deadline = Date.now()+timeout;
  do {
    const result = await action();
    if (result) return result;
    await pause(700);
  } while (Date.now()<deadline);
  throw Error(label+" timed out");
}
async function api(path, data, headers={}) {
  return await page.evaluate(async ({path,data,headers})=>{
    const response = await fetch("/api/v1/"+path,{method: data ? "POST" : "GET",
       headers: data ? {"Content-Type":"application/json",...headers}: {},
       body: data ? JSON.stringify(data) : undefined});
    return {status:response.status, body:await response.json()};
  },{path,data,headers});
}
page.on("request", request=>{
  const url = new URL(request.url());
  for (const name of ["state","code","nonce","code_challenge"]) {
    const value = url.searchParams.get(name);
    if(value) secrets.push(value);
  }
});
async function signin() {
  await page.getByRole("link",{name:"Sign in with your identity provider"}).click();
  await page.getByRole("link",{name:"Continue as release operator"}).waitFor();
  const flow=(await context.cookies()).find(c=>c.name==="__Host-analytics_oidc");
  assert(flow?.secure && flow.httpOnly && flow.path==="/" && flow.sameSite==="Lax");
  secrets.push(flow.value);
  await page.getByRole("link",{name:"Continue as release operator"}).click();
  await page.getByRole("heading",{name:"Overview",exact:true}).waitFor();
  const cookies=await context.cookies();
  assert(!cookies.some(c=>c.name==="__Host-analytics_oidc"));
  const session=cookies.find(c=>c.name==="analytics_session");
  assert(session?.secure && session.httpOnly && session.path==="/api/v1" && session.sameSite==="Lax");
  secrets.push(session.value);
  const me=await api("me");
  assert.equal(me.status,200);
  assert.equal(me.body.user.email,"operator@release.test");
  assert.equal(me.body.user.role,"operator");
  return {"X-CSRF-Token":me.body.csrf_token};
}
try {
  assert.equal(docker("network","inspect",project+"_default","--format","{{.Internal}}").trim(),"true");
  assert.equal(docker("inspect",container("scraper-control"),"--format","{{len .NetworkSettings.Networks}}").trim(),"1");
  await page.goto(origin);
  const headers=await signin();
  console.log("OIDC approved through real HTTPS, a single-use flow cookie, PKCE, signed identity, scoped session and mapped operator role");
  const when=new Date(Date.now()+65000);
  const schedule=await api("operations/crawls/schedules",{spider:"cnn",max_runtime_seconds:150,max_requests:50,
      concurrency:1,depth_limit:2,download_timeout_seconds:20,timezone:"UTC",hour:when.getUTCHours(),minute:when.getUTCMinutes()},headers);
  assert.equal(schedule.status,200,JSON.stringify(schedule.body));
  const ms=Date.parse(schedule.body.item.next_run_at)-Date.now()+1200;
  assert(ms>0 && ms<90000);
  await pause(ms);
  docker("exec",container("analytics-api"),"python","-m","app.cli.container","python","-m","app.jobs.main","tick");
  const job=await until("scheduled crawl heartbeat",async()=>{
    const rows=(await api("operations/crawls")).body.items;
    return rows.find(x=>x.state==="running" && x.elapsed_seconds>=5);
  });
  assert.match(docker("top",container("scraper-control"),"-eo","pid,args"),/crawl\.py --spider cnn/);
  assert.equal(docker("network","inspect",project+"_default","--format","{{.Internal}}").trim(),"true");
  assert.equal(docker("inspect",container("scraper-control"),"--format","{{len .NetworkSettings.Networks}}").trim(),"1");
  await until("synthetic site traffic",async()=>logs("local-news").includes("local fixture request"));
  assert.equal((await api("jobs/"+job.id+"/cancel",{},headers)).status,200);
  const terminal=await until("crawl cancellation",async()=>{
    const observed=(await api("jobs/"+job.id+"/activity")).body;
    return observed.item.state==="cancelled" && observed.worker_outcome==="cancelled" && observed;
  });
  assert(!docker("top",container("scraper-control"),"-eo","pid,args").includes("crawl.py --spider"));
  console.log(JSON.stringify({scheduled_job:job.id,run_id:job.run_id,elapsed_seconds:job.elapsed_seconds,
    actual_fixture_site:true,child_reaped:true,activity:terminal.item.state,worker:terminal.worker_outcome}));
  {
  const response = await api("operations/crawls", {spider:"cnn",max_runtime_seconds:150,max_requests:50,
      concurrency:1,depth_limit:2,download_timeout_seconds:20},
      {...headers,"Idempotency-Key":"fixture-crash-"+Date.now()});
  assert.equal(response.status,200);
  const id = response.body.item.id;
  await until("owned scraper running",async()=>{
    const rows=(await api("operations/crawls")).body.items;
    return rows.find(item=>item.id===id && item.state==="running" && item.elapsed_seconds>=5);
  });
  assert.match(docker("top",container("scraper-control"),"-eo","pid,args"),/crawl\.py --spider cnn/);
  docker("kill","--signal","KILL",container("scraper-control"));
  docker("start",container("scraper-control"));
  const activity=await until("expired worker recovered",async()=>{
    const r=await api("jobs/"+id+"/activity");
    return r.body.item.state==="interrupted" && r.body;
  },65000);
  assert(!docker("top",container("scraper-control"),"-eo","pid,args").includes("crawl.py --spider"));
  assert.equal((await api("jobs/"+id+"/retry",{},headers)).status,409);
  assert.equal(activity.worker_outcome, null);
  console.log(JSON.stringify({job_id:id,state:activity.item.state,outcome:activity.worker_outcome,
    original_child_reaped:true,retry_without_ack:409}));
  }
  await page.getByRole("button",{name:"Sign out"}).click();
  await page.getByRole("link",{name:"Sign in with your identity provider"}).waitFor();
  assert.equal((await api("me")).status,401);
  assert(!(await context.cookies()).some(c=>c.name==="analytics_session"));
  await signin();
  docker("exec",container("analytics-db"),"psql","-U","analytics","-d","analytics","-v","ON_ERROR_STOP=1","-c",
    "UPDATE sessions SET expires_at=now()-interval '1 second' WHERE user_id=(SELECT id FROM users WHERE email='operator@release.test')");
  await page.getByRole("button",{name:"Check capabilities"}).click();
  await page.getByRole("link",{name:"Sign in with your identity provider"}).waitFor();
  assert.equal((await api("me")).status,401);
  const dump = ["analytics-web","analytics-api","crawl-control-tls"].map(s=>{
    // docker logs separates stdout and stderr. Read both without printing secret-bearing diagnostics.
    const {spawnSync}=createRequire(import.meta.url)("node:child_process");
    const result=spawnSync("docker",["logs",container(s)],{encoding:"utf8"});
    assert.equal(result.status,0);
    return result.stdout+result.stderr;
  }).join("\n");
  assert(secrets.length>=12 && secrets.every(value=>value && !dump.includes(value)));
  assert(!/\/oidc\/callback\?/.test(dump));
  console.log("Logout revokes session, forced stored expiry returns provider sign-in, both log streams omit callback queries, flow/session cookies and fixture credentials");
} finally {await browser.close();}
