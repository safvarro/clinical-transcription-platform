class PCMProcessor extends AudioWorkletProcessor {
    constructor() {
        super();
        this.buffer = new Float32Array(0);
        this.targetBufferSize = 1600; // 100ms @ 16kHz
    }

    process(inputs, outputs, parameters) {
        const input = inputs[0];
        if (input.length > 0) {
            const channelData = input[0];
            
            // Accumulate samples
            const newBuffer = new Float32Array(this.buffer.length + channelData.length);
            newBuffer.set(this.buffer, 0);
            newBuffer.set(channelData, this.buffer.length);
            this.buffer = newBuffer;
            
            // Send when we have enough samples
            if (this.buffer.length >= this.targetBufferSize) {
                this.port.postMessage(this.buffer.slice(0, this.targetBufferSize));
                
                // Keep remaining samples
                if (this.buffer.length > this.targetBufferSize) {
                    this.buffer = this.buffer.slice(this.targetBufferSize);
                } else {
                    this.buffer = new Float32Array(0);
                }
            }
        }
        return true;
    }
}

registerProcessor('pcm-processor', PCMProcessor); 
