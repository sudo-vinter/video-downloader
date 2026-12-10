package io.github.sudovinter.videodownloader

import java.net.URI

/** Pure parsing of HLS playlists, subtitles included. */
object Hls {
    data class Variant(val height: Int, val bandwidth: Long, val url: String, val audio: String)
    data class Master(val variants: List<Variant>, val subtitles: List<Pair<String, String>>)

    /** [range] is "offset to length", [key] the AES-128 key address (empty if clear). */
    data class Segment(val url: String, val range: Pair<Long, Long>?, val key: String, val iv: ByteArray?)

    class Protected : Exception("This video is DRM protected and cannot be downloaded")

    fun resolve(base: String, ref: String): String = URI(base).resolve(ref.trim().replace(" ", "%20")).toString()

    fun attrs(line: String): Map<String, String> =
        Regex("""([A-Z0-9-]+)=("[^"]*"|[^,]*)""").findAll(line.substringAfter(':'))
            .associate { it.groupValues[1] to it.groupValues[2].trim('"') }

    fun master(text: String, base: String): Master {
        val audio = mutableMapOf<String, String>()
        val subs = mutableListOf<Pair<String, String>>()
        for (line in text.lineSequence().filter { it.startsWith("#EXT-X-MEDIA:") }) {
            val a = attrs(line)
            val uri = a["URI"] ?: continue
            val group = a["GROUP-ID"] ?: ""
            if (a["TYPE"] == "AUDIO" && (group !in audio || a["DEFAULT"] == "YES")) audio[group] = resolve(base, uri)
            if (a["TYPE"] == "SUBTITLES") subs += (a["LANGUAGE"] ?: a["NAME"] ?: "sub") to resolve(base, uri)
        }
        val out = mutableListOf<Variant>()
        var info: Map<String, String>? = null
        for (line in text.lineSequence().map { it.trim() }) {
            if (line.startsWith("#EXT-X-STREAM-INF:")) info = attrs(line)
            else if (info != null && line.isNotEmpty() && !line.startsWith("#")) {
                val height = info["RESOLUTION"]?.substringAfter('x')?.toIntOrNull() ?: 0
                out += Variant(height, info["BANDWIDTH"]?.toLongOrNull() ?: 0, resolve(base, line),
                    audio[info["AUDIO"]] ?: "")
                info = null
            }
        }
        return Master(out.sortedWith(compareByDescending<Variant> { it.height }.thenByDescending { it.bandwidth }), subs)
    }

    fun segments(text: String, base: String): List<Segment> {
        val out = mutableListOf<Segment>()
        var key = ""
        var iv: ByteArray? = null
        var sequence = 0L
        var range: Pair<Long, Long>? = null
        var nextOffset = 0L

        fun byteRange(value: String): Pair<Long, Long> {
            val length = value.substringBefore('@').toLong()
            val offset = if ('@' in value) value.substringAfter('@').toLong() else nextOffset
            nextOffset = offset + length
            return offset to length
        }

        for (line in text.lineSequence().map { it.trim() }.filter { it.isNotEmpty() }) {
            when {
                line.startsWith("#EXT-X-MEDIA-SEQUENCE:") -> sequence = line.substringAfter(':').toLong()
                line.startsWith("#EXT-X-KEY:") -> {
                    val a = attrs(line)
                    val method = a["METHOD"] ?: "NONE"
                    if (method == "NONE") key = ""
                    else {
                        val format = a["KEYFORMAT"] ?: "identity"
                        if (method != "AES-128" || format != "identity") throw Protected()
                        key = resolve(base, a.getValue("URI"))
                    }
                    iv = a["IV"]?.removePrefix("0x")?.removePrefix("0X")?.padStart(32, '0')
                        ?.chunked(2)?.map { it.toInt(16).toByte() }?.toByteArray()
                }
                line.startsWith("#EXT-X-MAP:") -> {  // the header of fragmented MP4
                    val a = attrs(line)
                    val mapRange = a["BYTERANGE"]?.let(::byteRange)
                    out += Segment(resolve(base, a.getValue("URI")), mapRange, "", null)
                }
                line.startsWith("#EXT-X-BYTERANGE:") -> range = byteRange(line.substringAfter(':'))
                !line.startsWith("#") -> {
                    val counter = ByteArray(16)
                    for (i in 0 until 8) counter[15 - i] = (sequence shr (8 * i)).toByte()
                    out += Segment(resolve(base, line), range, key, if (key.isEmpty()) null else iv ?: counter)
                    sequence++
                    range = null
                }
            }
        }
        return out
    }

    /** Join the WebVTT segments of a subtitle track, dropping repeated cues. */
    fun mergeVtt(parts: List<String>): String {
        val cues = LinkedHashSet<String>()
        for (part in parts) part.replace("\r", "").split(Regex("\n\\s*\n"))
            .filter { "-->" in it }.forEach { cues += it.trim() }
        return "WEBVTT\n\n" + cues.joinToString("\n\n") + "\n"
    }
}
