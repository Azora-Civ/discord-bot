/*
 * The updater of the macros. run.js, which players paste into jsMacros, downloads this from the bot's API on every
 * start, keeps a copy, and calls update() and start(). run.js makes sure that only one press at a time updates, and that
 * nothing updates while a job runs. Runs in jsMacros (GraalJS), not in the bot. Anyone can download it, so no secrets in here. The last line tells run.js that it's complete.
 */
const { Files, Paths } = java.nio.file
const path = p => Paths.get(p).toAbsolutePath().normalize()
const read = p => Files.exists(p) ? String(Files.readString(p)).trim() : ""
const remove = f => { f.listFiles()?.forEach(remove); f.delete() }

const VERSION = /^v\d+\.\d+\.\d+(-[a-z]+\.\d+)?$/ // it becomes a folder name
const SAY = /^\/g [\w-]{1,40} [\w :-]{1,59}$/ // all the API can make a player say: a message in a group
const RETRY_MS = 10 * 60_000 // after a failed sign-in, when there is a version to run meanwhile
const SIGN_IN_MS = 60_000

const root = path("config/jsMacros/.azora")
const old_install = path("config/jsMacros/cache/azora") // where run.js put the bot when it came from GitHub
const account = String(Player.getPlayer()?.getUUID() ?? "")
const key_file = root.resolve(`keys/${account}.key`)
let api

const installed = () => read(root.resolve("bot/current.txt"))

/** The folder of the bot to start, or null when there is none. */
function bot_dir() {
    const current = installed()
    return [current && root.resolve(`bot/${current}`), old_install].find(d => d && Files.exists(d.resolve("main.js"))) ?? null
}

function channel() {
    for (const file of [root.resolve("config.json"), path("config/jsMacros/azora_data/config.json")]) {
        try {
            if (Files.exists(file)) return /beta|debug/.test(JSON.parse(read(file)).values.version) ? "beta" : "release"
        } catch {}
    }
    return "release"
}

/** An answer other than 200 or 202. */
class Refused extends Error {
    constructor(status, message) {
        super(message)
        this.status = status
    }
}

const text = stream => new java.util.Scanner(stream, "UTF-8").useDelimiter("\\A").next()
const json = connection => JSON.parse(text(connection.getInputStream()))

/** Ask the API. Returns the connection, once it has answered. */
function ask(method, address, secret) {
    const connection = new java.net.URL(api + address).openConnection()
    connection.setConnectTimeout(5000)
    connection.setReadTimeout(address.endsWith(".zip") ? 20000 : 5000)
    connection.setInstanceFollowRedirects(false)
    connection.setRequestMethod(method)
    connection.setRequestProperty("User-Agent", "azora-macros")
    connection.setRequestProperty("X-Account", account)
    connection.setRequestProperty("X-Version", installed())
    if (secret) connection.setRequestProperty("Authorization", `Bearer ${secret}`)
    if (method === "POST") {
        connection.setDoOutput(true)
        connection.getOutputStream().close() // everything is in the headers
    }
    const status = connection.getResponseCode()
    if (status === 200 || status === 202) return connection
    let message
    try { message = JSON.parse(text(connection.getErrorStream())).error } catch {}
    throw new Refused(status, message ?? `Azora's server answered with HTTP ${status}.`)
}

/** Say a code in chat, so that Azora's Discord bot sees who you are. Saves the key it gives. */
function sign_in() {
    const failed_at = Number(GlobalVars.getString("azora:sign_in_failed") ?? 0)
    if (bot_dir() && Date.now() - failed_at < RETRY_MS) throw new Error("not signed in. Trying again in a few minutes.")
    // The same check as on_civmc in lib/world.js of the macros
    const header = (World.getTabListHeader()?.getString() ?? "").replace(/§./g, "")
    if (!/\bmain:\s*\d+/i.test(header)) throw new Error("join CivMC to sign in, then press the key again.")

    GlobalVars.putString("azora:sign_in_failed", String(Date.now())) // until it works
    const { ticket, say } = json(ask("POST", "/v1/link"))
    if (!SAY.test(say)) throw new Error("the server gave an invalid sign-in message.")
    Chat.log("[azora] Signing in...")
    Chat.say(say)
    for (const until = Date.now() + SIGN_IN_MS; Date.now() < until;) {
        Time.sleep(2000)
        const answer = ask("GET", "/v1/link", ticket)
        if (answer.getResponseCode() === 202) continue
        Files.createDirectories(key_file.getParent())
        Files.writeString(key_file, json(answer).key)
        GlobalVars.remove("azora:sign_in_failed")
        Chat.log("§a[azora] Signed in.")
        return
    }
    throw new Error("the sign-in message didn't reach Discord. Are you in the group it was said in?")
}

function install(tag, sha256) {
    // Signing in takes a while, and /bot commands work meanwhile
    if (GlobalVars.getBoolean("running:azora_bot")) throw new Error("a job was started. Updating the next time.")
    Chat.log(`[azora] Updating to ${tag}...`)
    const zip = ask("GET", `/v1/release/${tag}/bot.zip`, read(key_file)).getInputStream().readAllBytes()
    const hash = java.security.MessageDigest.getInstance("SHA-256").digest(zip)
    if (String(java.util.HexFormat.of().formatHex(hash)) !== sha256) throw new Error("the download is damaged.")

    const bot = root.resolve("bot"), dir = bot.resolve(tag), previous = installed()
    remove(dir.toFile()) // of an update that was cut off
    const files = new java.util.zip.ZipInputStream(new java.io.ByteArrayInputStream(zip))
    for (let f; f = files.getNextEntry();) {
        const to = dir.resolve(f.getName()).normalize()
        if (f.isDirectory() || !to.startsWith(dir)) continue
        Files.createDirectories(to.getParent())
        Files.copy(files, to)
    }
    if (!Files.exists(dir.resolve("main.js"))) throw new Error("the download is incomplete.")
    Files.writeString(bot.resolve("current.txt"), tag) // last: from here on it's the one that runs
    bot.toFile().listFiles().forEach(f => {
        if (f.isDirectory() && ![tag, previous].includes(String(f.getName()))) remove(f)
    })
}

/** Sign in if needed, and install the newest version. `address` is the API's, as run.js has it. */
function update(address) {
    api = address
    if (!account) throw new Error("join a world first.")
    try { Files.setAttribute(root, "dos:hidden", true) } catch {} // Windows doesn't hide names with a dot
    if (!read(key_file)) sign_in()

    const latest = () => json(ask("GET", `/v1/release?channel=${channel()}`, read(key_file)))
    let release
    try {
        release = latest()
    } catch (e) {
        if (e.status !== 401) throw e
        Files.deleteIfExists(key_file) // reset, or not used for a long time
        sign_in()
        release = latest()
    }
    if (!VERSION.test(release.version)) throw new Error("the server gave an invalid version.")
    if (release.version !== installed() || !Files.exists(root.resolve(`bot/${release.version}/main.js`)))
        install(release.version, release.sha256)
}

/** Start the installed version, if there is one. `was_running`: whether a job ran when the key was pressed. */
function start(was_running) {
    // Starting now would pause that job, or even stop it
    if (!was_running && GlobalVars.getBoolean("running:azora_bot")) return Chat.log("[azora] A job was started meanwhile.")
    const dir = bot_dir()
    if (!dir) return Chat.log("§c[azora] The macros aren't installed yet.")
    require(`${dir.resolve("main.js")}`)
    // The bot runs from the new place now, so the copy from GitHub can go.
    if (!dir.equals(old_install) && Files.exists(old_install)) remove(old_install.toFile())
}

module.exports = { update, start }
// end of updater
