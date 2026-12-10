package io.github.sudovinter.videodownloader

import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject

/** Bookmarks and history: newest first, one entry per address. */
class Marks(private val prefs: SharedPreferences, private val key: String, private val limit: Int) {
    fun all(): List<Pair<String, String>> {
        val array = JSONArray(prefs.getString(key, "[]"))
        return (0 until array.length()).map { array.getJSONObject(it).let { o -> o.getString("url") to o.getString("title") } }
    }

    private fun write(list: List<Pair<String, String>>) = prefs.edit().putString(key,
        JSONArray(list.map { JSONObject().put("url", it.first).put("title", it.second) }).toString()).apply()

    fun add(url: String, title: String) {
        if (url.startsWith("http")) write((listOf(url to title) + all().filter { it.first != url }).take(limit))
    }

    fun remove(url: String) = write(all().filter { it.first != url })
    fun clear() = write(emptyList())
}
