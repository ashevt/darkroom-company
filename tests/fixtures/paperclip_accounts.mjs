// Only invoked inside company_smoke's disposable server, never against a board URL.
import assert from "node:assert/strict"
import { randomUUID } from "node:crypto"
import { readFileSync, realpathSync } from "node:fs"
import { dirname, join } from "node:path"

const [server, pidFile, companyId, ...agents] = process.argv.slice(2)
assert.equal(readFileSync("fixture", "utf8"), "synthetic")
const [, dbDir, , port] = readFileSync(pidFile, "utf8").split("\n")
assert.equal(realpathSync(dbDir), realpathSync(dirname(pidFile)))
assert.ok(realpathSync(dbDir).startsWith(process.cwd() + "/"))
assert.match(port, /^\d+$/)
const { aiConnectionService } = await import(join(dirname(server), "services/ai-connections.js"))
const { createDb, authUsers, companyMemberships } = await import(join(dirname(server), "../../db/dist/index.js"))
const db = createDb(`postgres://paperclip:paperclip@127.0.0.1:${port}/paperclip`)
const connections = aiConnectionService(db)
const binding = { mode: "responsible_user", provider: "openai", method: "api_key" }
const select = (userId, agentId, choice = binding) =>
  connections.select({ userId, agentId, companyId, binding: choice, adapterType: "codex_local" })
const save = (user, ownership) => connections.save(companyId, user, {
  provider: "openai", method: "api_key", name: randomUUID(), ownership, allAgents: true, agentIds: [],
}, "fixture-" + randomUUID())

try {
  const users = Array.from({ length: 5 }, () => randomUUID())
  const now = new Date()
  for (const id of users) {
    await db.insert(authUsers).values({
      id, name: "Fixture", email: id + "@example.invalid", createdAt: now, updatedAt: now,
    })
    await db.insert(companyMemberships).values({ companyId, principalType: "user", principalId: id })
  }
  const shared = await save(users[0], "shared")
  const ids = new Set()
  for (const user of users.slice(0, 2)) {
    const personal = await save(user, "personal")
    ids.add(personal.grantId)
    for (const agent of agents) {
      const { attribution } = await select(user, agent)
      assert.equal(attribution.responsibleUserId, user)
      assert.equal(attribution.grantId, personal.grantId)
    }
  }
  assert.equal(ids.size, 2)
  assert.equal(agents.length, 4)
  await assert.rejects(select(users[2], agents[0]), e => e.details?.code === "ai_connection_default_missing")
  const explicit = { ...binding, ...shared, mode: "shared" }
  assert.equal((await select(users[2], agents[0], explicit)).attribution.grantId, shared.grantId)
  // No provider calls. Exercise the installed resolver with the subscription metadata too.
  const subscriptions = new Set()
  for (const user of users.slice(3)) {
    const account = await connections.save(companyId, user, {
      provider: "openai", method: "subscription", name: randomUUID(), ownership: "personal",
      allAgents: true, agentIds: [],
    }, "offline-fixture-" + randomUUID())
    subscriptions.add(account.grantId)
    for (const agent of agents) {
      const { attribution } = await select(user, agent, { ...binding, method: "subscription" })
      assert.equal(attribution.responsibleUserId, user)
      assert.equal(attribution.grantId, account.grantId)
      assert.equal(attribution.method, "subscription")
      assert.equal(attribution.mode, "responsible_user")
    }
  }
  assert.equal(subscriptions.size, 2)
  // The provider default determines the payment method even when the role requests a subscription.
  const apiUser = await select(users[0], agents[0], { ...binding, method: "subscription" })
  assert.equal(apiUser.attribution.method, "api_key")
  console.log("Stock selection passed for personal API and subscription fixtures, missing default and shared key.")
} finally {
  await db.$client.end()
}
