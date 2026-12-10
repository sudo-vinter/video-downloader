package io.github.sudovinter.videodownloader

import java.net.URI

/** Tidy file names and the ad host list. Same rules as the desktop app. */
object Names {
    private val prefix = Regex("""^\s*(watch|download|stream)\s+""", RegexOption.IGNORE_CASE)
    private val noise = Regex(
        """(\s+(english (sub|dub)(bed)?|online( (for )?free)?|free online|full hd|in hd))+(?=\s*$|\s+[|·•—–-]\s)""",
        RegexOption.IGNORE_CASE)
    private val split = Regex("""\s+[|·•—–-]\s+""")
    private val numbered = Regex("""\b(episode|ep\.?|e)\s*\d+|\bS\d+\s*E\d+""", RegexOption.IGNORE_CASE)

    fun host(url: String): String = runCatching { URI(url).host }.getOrNull()?.lowercase() ?: ""

    private fun isSiteName(part: String, url: String): Boolean {
        val compact = part.lowercase().filter { it.isLetterOrDigit() }
        return compact.isNotEmpty() && host(url).split('.').dropLast(1)
            .any { it.length > 2 && it != "www" && it in compact && compact.length <= it.length + 6 }
    }

    fun episode(url: String): Int? {
        val query = Regex("""[?&](?:ep|episode)=(\d{1,4})(?!\d)""").find(url)
        val path = Regex("""(?<![a-z])(?:episode|ep)[-_/ ]?(\d{1,4})(?!\d)""", RegexOption.IGNORE_CASE)
            .find(runCatching { URI(url).path }.getOrNull() ?: "")
        return (query ?: path)?.groupValues?.get(1)?.toInt()
    }

    fun clean(title: String, url: String): String {
        val pieces = title.split(split).filter { it.isNotBlank() }.toMutableList()
        while (pieces.size > 1 && isSiteName(pieces.last(), url)) pieces.removeAt(pieces.lastIndex)
        while (pieces.size > 1 && isSiteName(pieces.first(), url)) pieces.removeAt(0)
        var out = pieces.joinToString(" - ").replace(prefix, "").replace(noise, "").trim(' ', '-', '|', '·')
        if (out.isEmpty()) return title.trim()
        val number = episode(url)
        if (number != null && !numbered.containsMatchIn(out)) out += " - Episode %02d".format(number)
        return out
    }

    fun safe(title: String): String =
        title.replace(Regex("""[\\/:*?"<>|\x00-\x1f]+"""), " ").trim(' ', '.').take(100).ifEmpty { "video" }
}

class AdBlock(lines: Sequence<String>) {
    private val hosts = lines.map { it.substringBefore('#').trim().lowercase() }.filter { it.isNotEmpty() }.toSet()

    fun blocks(url: String): Boolean {
        val labels = Names.host(url).split('.')
        return (0 until labels.size - 1).any { labels.drop(it).joinToString(".") in hosts }
    }

    companion object {
        private val secondLevel = setOf("co", "com", "net", "org", "gov", "ac", "edu")

        fun site(url: String): String {
            val labels = Names.host(url).split('.')
            val take = if (labels.size > 2 && labels[labels.size - 2] in secondLevel && labels.last().length == 2) 3 else 2
            return labels.takeLast(take).joinToString(".")
        }
    }
}
