/**
 * JANASEVA AI - Real-Time Voice AudioWorklet Processor
 * Downsamples mic input to 16 kHz 16-bit mono Little-Endian PCM in 20 ms frames (640 bytes / 320 samples).
 */

class PcmWorkletProcessor extends AudioWorkletProcessor {
    constructor() {
        super();
        this.targetSampleRate = 16000;
        this.frameSizeSamples = 320; // 20ms at 16kHz = 320 samples = 640 bytes (int16)

        // Resampling & buffering state
        this.inputBuffer = [];
        this.outputBuffer = new Int16Array(this.frameSizeSamples);
        this.outputIndex = 0;
        this.sourceSampleIndex = 0;
    }

    process(inputs) {
        const input = inputs[0];
        if (!input || input.length === 0) return true;

        const channelData = input[0];
        if (!channelData || channelData.length === 0) return true;

        const actualRate = (typeof sampleRate !== 'undefined' && sampleRate > 0) ? sampleRate : 48000;
        const ratio = actualRate / this.targetSampleRate;

        // If mic already at 16 kHz, copy directly
        if (actualRate === this.targetSampleRate) {
            for (let i = 0; i < channelData.length; i++) {
                const s = Math.max(-1, Math.min(1, channelData[i]));
                const intVal = s < 0 ? s * 0x8000 : s * 0x7FFF;
                this.outputBuffer[this.outputIndex++] = intVal;

                if (this.outputIndex >= this.frameSizeSamples) {
                    this.flushFrame();
                }
            }
            return true;
        }

        // Resample via linear interpolation
        // Append input samples to inputBuffer
        for (let i = 0; i < channelData.length; i++) {
            this.inputBuffer.push(channelData[i]);
        }

        while (this.sourceSampleIndex + ratio < this.inputBuffer.length) {
            const index = Math.floor(this.sourceSampleIndex);
            const nextIndex = index + 1;
            const fraction = this.sourceSampleIndex - index;

            const s0 = this.inputBuffer[index] || 0;
            const s1 = this.inputBuffer[nextIndex] || s0;
            const interpolated = s0 + fraction * (s1 - s0);

            // Clamp and convert to 16-bit integer
            const clamped = Math.max(-1, Math.min(1, interpolated));
            const intVal = clamped < 0 ? clamped * 0x8000 : clamped * 0x7FFF;
            this.outputBuffer[this.outputIndex++] = intVal;

            if (this.outputIndex >= this.frameSizeSamples) {
                this.flushFrame();
            }

            this.sourceSampleIndex += ratio;
        }

        // Prune consumed input buffer samples
        const removeCount = Math.floor(this.sourceSampleIndex);
        if (removeCount > 0) {
            this.inputBuffer.splice(0, removeCount);
            this.sourceSampleIndex -= removeCount;
        }

        return true;
    }

    flushFrame() {
        // Send a complete 20 ms frame (640 bytes) as binary ArrayBuffer
        const bufferCopy = new ArrayBuffer(this.outputBuffer.byteLength);
        new Int16Array(bufferCopy).set(this.outputBuffer);
        this.port.postMessage(bufferCopy, [bufferCopy]);
        this.outputIndex = 0;
    }
}

registerProcessor('pcm-worklet-processor', PcmWorkletProcessor);
