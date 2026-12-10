package io.github.sudovinter.videodownloader

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class Item(
    val id: Long,
    val url: String,
    val kind: String,          // "file" or "hls"
    var title: String,
    val page: String,
    val headers: Map<String, String>,
    val audio: String = "",
    val subs: List<Pair<String, String>> = emptyList(),  // language to address
    var status: String = "queued",   // queued, running, paused, done, error
    var done: Long = 0,
    var total: Long = 0,
    var error: String = "",
    var uri: String = "",            // the finished video in Download/
    var subUris: List<String> = emptyList(),
    val height: Int = 0,             // for "page" downloads: 0 best, -1 audio only
    var favorite: Boolean = false,
    var path: String = "",           // set while the file is in the private folder
    var subPaths: List<String> = emptyList(),
)

/** The download list, kept as one small JSON file. */
object Store {
    private var file: File? = null
    private val items = mutableListOf<Item>()

    @Synchronized
    fun load(context: Context) {
        if (file != null) return
        val f = File(context.filesDir, "downloads.json")
        file = f
        if (!f.exists()) return
        val array = runCatching { JSONArray(f.readText()) }.getOrElse { return }
        for (i in 0 until array.length()) {
            val o = array.getJSONObject(i)
            val headers = o.getJSONObject("headers")
            val subs = o.getJSONArray("subs")
            val subUris = o.getJSONArray("subUris")
            val status = o.getString("status")
            items += Item(
                o.getLong("id"), o.getString("url"), o.getString("kind"), o.getString("title"), o.getString("page"),
                headers.keys().asSequence().associateWith { headers.getString(it) }, o.getString("audio"),
                (0 until subs.length()).map { subs.getJSONArray(it).let { p -> p.getString(0) to p.getString(1) } },
                // whatever was running when the app was closed can be resumed
                if (status == "running" || status == "queued") "paused" else status,
                o.getLong("done"), o.getLong("total"), o.getString("error"), o.getString("uri"),
                (0 until subUris.length()).map { subUris.getString(it) },
                o.optInt("height"), o.optBoolean("favorite"), o.optString("path"),
                o.optJSONArray("subPaths")?.let { a -> (0 until a.length()).map { a.getString(it) } } ?: emptyList(),
            )
        }
    }

    @Synchronized
    fun save() {
        val array = JSONArray()
        for (i in items) array.put(JSONObject().apply {
            put("id", i.id); put("url", i.url); put("kind", i.kind); put("title", i.title); put("page", i.page)
            put("headers", JSONObject(i.headers)); put("audio", i.audio)
            put("subs", JSONArray(i.subs.map { JSONArray(listOf(it.first, it.second)) }))
            put("status", i.status); put("done", i.done); put("total", i.total); put("error", i.error)
            put("uri", i.uri); put("subUris", JSONArray(i.subUris))
            put("height", i.height); put("favorite", i.favorite); put("path", i.path); put("subPaths", JSONArray(i.subPaths))
        })
        val target = file ?: return
        val temp = File(target.path + ".tmp")
        temp.writeText(array.toString())
        temp.renameTo(target)
    }

    @Synchronized fun all(): List<Item> = items.toList().reversed()
    @Synchronized fun get(id: Long) = items.firstOrNull { it.id == id }
    @Synchronized fun add(item: Item) { items += item; save() }
    @Synchronized fun remove(id: Long) { items.removeAll { it.id == id }; save() }

    fun duplicate(url: String, page: String, title: String): Item? = all().filter { it.path.isEmpty() }.firstOrNull {
        it.url == url || it.page.substringBefore('#') == page.substringBefore('#') || it.title.equals(title, true)
    }
}
