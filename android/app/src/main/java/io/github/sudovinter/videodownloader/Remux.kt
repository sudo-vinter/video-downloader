package io.github.sudovinter.videodownloader

import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMuxer
import java.io.File
import java.nio.ByteBuffer

/** Copies the streams of one or two files into an MP4 without re-encoding. */
object Remux {
    private class Track(val extractor: MediaExtractor, val output: Int)

    fun toMp4(inputs: List<File>, out: File): Boolean {
        val tracks = mutableListOf<Track>()
        var muxer: MediaMuxer? = null
        return try {
            val m = MediaMuxer(out.path, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            muxer = m
            val taken = mutableSetOf<String>()
            var bufferSize = 4 shl 20
            for (input in inputs) {
                val count = MediaExtractor().apply { setDataSource(input.path) }.let { e -> e.trackCount.also { e.release() } }
                for (index in 0 until count) {
                    val e = MediaExtractor().apply { setDataSource(input.path) }
                    val format = e.getTrackFormat(index)
                    val type = format.getString(MediaFormat.KEY_MIME)!!.substringBefore('/')
                    if ((type == "video" || type == "audio") && taken.add(type)) {
                        if (format.containsKey(MediaFormat.KEY_MAX_INPUT_SIZE))
                            bufferSize = maxOf(bufferSize, format.getInteger(MediaFormat.KEY_MAX_INPUT_SIZE))
                        e.selectTrack(index)
                        tracks += Track(e, m.addTrack(format))
                    } else e.release()
                }
            }
            if (tracks.isEmpty()) return false
            m.start()
            val buffer = ByteBuffer.allocate(bufferSize)
            val info = MediaCodec.BufferInfo()
            val start = tracks.minOf { maxOf(0L, it.extractor.sampleTime) }
            // write the samples of all tracks in time order
            while (true) {
                val t = tracks.filter { it.extractor.sampleTime >= 0 }.minByOrNull { it.extractor.sampleTime } ?: break
                val size = t.extractor.readSampleData(buffer, 0)
                if (size < 0) break
                val key = t.extractor.sampleFlags and MediaExtractor.SAMPLE_FLAG_SYNC != 0
                info.set(0, size, maxOf(0L, t.extractor.sampleTime - start), if (key) MediaCodec.BUFFER_FLAG_KEY_FRAME else 0)
                m.writeSampleData(t.output, buffer, info)
                t.extractor.advance()
            }
            m.stop()
            true
        } catch (e: Exception) {
            out.delete()
            false
        } finally {
            runCatching { muxer?.release() }
            tracks.forEach { it.extractor.release() }
        }
    }
}
