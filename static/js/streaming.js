class StreamingHandler {
    constructor() {
        // Core streaming state
        this.isStreaming = false;
        this.streamStartTime = null;
        this.messageCount = 0;
        this.sessionId = null;
        this.socket = null;
        this.selectedModel = 'AWS Transcribe';

        // Audio processing
        this.mediaStream = null;
        this.audioContext = null;
        this.scriptProcessor = null;
        this.workletNode = null; // For Deepgram audio worklet
        this.partialResultElement = null;

        // Performance monitoring
        this.durationInterval = null;
        this.heartbeatInterval = null;
        this.performanceMonitor = null;
        this.latencyValues = [];
        this.lastTranscriptionTime = null;
        this.lastHeartbeatTime = null;

        // First word latency tracking
        this.firstWordDetected = false;
        this.firstWordLatencyMs = null;
        this.firstWordTimestamp = null;

        // Diarization and speaker management
        this.processingMessages = new Map();
        this.conversationContext = [];
        this.lastSpeakerAssignment = null;
        this.speakerMapping = new Map(); // Track AWS speaker IDs to display names
        this.speakerCounter = 0; // For generating display names
        this.awsDiarizationEnabled = true; // Flag to track if AWS diarization is working
        this.diarizationTimeout = null; // Timeout for diarization detection
        this.speakerConsolidation = new Map(); // Map AWS speaker IDs to consolidated speakers
        this.consolidatedSpeakerCount = 0; // Count of consolidated speakers
        this.maxConsolidatedSpeakers = 2; // Maximum number of speakers to consolidate to (default for 2-speaker conversations)

        // AssemblyAI polling
        this.assemblyaiResultsPollingInterval = null;
        this.assemblyaiLatencyPollingInterval = null;

        // Audio configuration
        this.audioConfig = {
            sampleRate: 16000,
            channelCount: 1,
            chunkSize: 1600,
            bufferSize: 2048,
            enableBatching: false,
            enableBuffering: false
        };

        this.initializeEventListeners();
    }

    // Event Listeners
    initializeEventListeners() {
        const startButton = document.getElementById('startStreamingBtn');
        const stopButton = document.getElementById('stopStreamingBtn');
        const clearButton = document.getElementById('clearStreamingBtn');
        const modelSelect = document.getElementById('streamingService'); // This is now in sidebar
        const speakerToggle = document.getElementById('showSpeakers');

        if (startButton) {
            startButton.addEventListener('click', () => this.handleStartButtonClick());
        }

        if (stopButton) {
            stopButton.addEventListener('click', () => this.handleStopButtonClick());
        }

        if (clearButton) {
            clearButton.addEventListener('click', () => this.clearChat());
        }

        if (modelSelect) {
            modelSelect.addEventListener('change', () => this.handleModelChange());
        }

        if (speakerToggle) {
            speakerToggle.addEventListener('change', () => this.handleSpeakerToggle());
        }
    }

    handleModelChange() {
        const modelSelect = document.getElementById('streamingService'); // Changed from streamingModel
        this.selectedModel = modelSelect.value;

        console.log('Model changed to:', this.selectedModel);

        // Update model display in stats
        const currentModelDisplay = document.getElementById('currentModel');
        if (currentModelDisplay) {
            currentModelDisplay.textContent = this.selectedModel;
        }

        // Update status
        this.updateStatus(`Ready to stream with ${this.selectedModel}`, 'ready');
    }

    // Core Streaming Methods
    async startStreaming() {
        const micTest = await this.testMicrophoneAccess();
        if (!micTest) {
            this.updateStatus('Microphone test failed - please check permissions');
            return;
        }

        // Reset conversation context for new session
        this.conversationContext = [];
        this.lastSpeakerAssignment = null;
        this.processingMessages.clear();

        // Reset diarization state
        this.speakerMapping.clear();
        this.speakerCounter = 0;
        this.awsDiarizationEnabled = true;
        this.speakerConsolidation.clear();
        this.consolidatedSpeakerCount = 0;

        if (this.diarizationTimeout) {
            clearTimeout(this.diarizationTimeout);
            this.diarizationTimeout = null;
        }

        // Reset first word latency tracking
        this.firstWordDetected = false;
        this.firstWordLatencyMs = null;
        this.firstWordTimestamp = null;
        this.updateFirstWordLatency(); // Reset display

        this.updateStatus('Initializing connection...', 'warning');

        if (this.selectedModel === 'AssemblyAI') {
            // AssemblyAI streaming
            this.startAssemblyAIStreaming();
        } else if (this.selectedModel === 'Deepgram') {
            // Deepgram Nova 3 streaming
            this.startDeepgramStreaming();
        } else {
            // AWS Transcribe streaming
            this.startAWSTranscribeStreaming();
        }
    }

    startAssemblyAIStreaming() {
        // Start AssemblyAI via REST API; server captures audio via sounddevice
        this.updateStatus('Starting AssemblyAI session...', 'warning');

        fetch('/start_streaming', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({})
        })
        .then(res => res.json())
        .then(data => {
            if (!data.success) {
                throw new Error(data.error || 'Failed to start AssemblyAI streaming');
            }

            this.isStreaming = true;
            this.streamStartTime = Date.now();
            this.sessionId = data.session_id;

            this.updateStatus('AssemblyAI streaming active - speak into your microphone', 'recording');
            this.updateButtonState('stop');
            this.startDurationTimer();

            // Start polling for results and latency
            this.startAssemblyAIResultsPolling();
            this.startAssemblyAILatencyPolling();

            console.log('🚀 AssemblyAI streaming started (REST) with session:', this.sessionId);
        })
        .catch(err => {
            console.error('AssemblyAI start error:', err);
            this.updateStatus('AssemblyAI Error: ' + err.message, 'error');
            this.isStreaming = false;
            this.updateButtonState('start');
        });
    }

    startAWSTranscribeStreaming() {
        // AWS Transcribe uses WebSocket
        this.initializeWebSocket();
    }

    async stopStreaming() {
        if (!this.isStreaming) return;

        this.updateStatus('Stopping streaming...', 'warning');

        if (this.selectedModel === 'AssemblyAI') {
            // Stop AssemblyAI streaming
            this.stopAssemblyAIStreaming();
        } else if (this.selectedModel === 'Deepgram') {
            // Stop Deepgram streaming
            this.stopDeepgramStreaming();
        } else {
            // Stop AWS Transcribe streaming
            this.stopAWSTranscribeStreaming();
        }
    }

    stopAssemblyAIStreaming() {
        // Stop polling
        if (this.assemblyaiResultsPollingInterval) {
            clearInterval(this.assemblyaiResultsPollingInterval);
            this.assemblyaiResultsPollingInterval = null;
        }

        if (this.assemblyaiLatencyPollingInterval) {
            clearInterval(this.assemblyaiLatencyPollingInterval);
            this.assemblyaiLatencyPollingInterval = null;
        }

        const sessionId = this.sessionId;
        this.isStreaming = false;
        this.sessionId = null;

        if (sessionId) {
            fetch('/stop_streaming', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ session_id: sessionId })
            }).catch(() => {});
        }

        this.updateStatus('AssemblyAI streaming stopped', 'ready');
        this.updateButtonState('start');
        this.stopDurationTimer();

        console.log('🛑 AssemblyAI streaming stopped (REST)');
    }

    stopAWSTranscribeStreaming() {
        // Stop AWS Transcribe streaming
        if (this.socket) {
            this.socket.emit('stop_transcribe_streaming');
        }

        this.stopAudioStreaming();
        this.stopHeartbeatMonitoring();

        this.isStreaming = false;
        this.sessionId = null;

        this.updateStatus('AWS Transcribe streaming stopped', 'ready');
        this.updateButtonState('start');

        console.log('🛑 AWS Transcribe streaming stopped');
    }

    startDeepgramStreaming() {
        // Start Deepgram Nova 3 streaming with live audio processing
        this.updateStatus('Starting Deepgram Nova 3 session...', 'warning');

        // Initialize WebSocket first (like AWS Transcribe does)
        this.initializeWebSocket();

        // Wait for socket connection before proceeding
        const startDeepgramSession = () => {
            if (!this.socket || !this.socket.connected) {
                console.log('Waiting for socket connection...');
                setTimeout(startDeepgramSession, 100);
                return;
            }

            console.log('Socket connected, starting Deepgram session');

            // Use the same session management as AWS/AssemblyAI
            this.socket.emit('start_transcribe_streaming', {
                model: this.selectedModel
            });

            // Set up socket event handlers for Deepgram
            this.socket.once('streaming_started', (data) => {
                console.log('📡 Deepgram streaming started:', data);
                this.sessionId = data.session_id;
                this.isStreaming = true;
                this.streamStartTime = Date.now();
                this.messageCount = 0;
                this.latencyValues = [];

                this.updateStreamingUI();
                this.startDurationTimer();
                this.updateStatus('Recording with Deepgram Nova 3', 'recording');

                // Start Deepgram-specific audio processing
                this.startDeepgramAudioProcessing();
                this.startPerformanceMonitoring();
            });

            this.socket.once('transcription_error', (data) => {
                console.error('❌ Deepgram streaming error:', data);
                this.updateStatus('Error: ' + data.error, 'error');
                alert('Failed to start Deepgram streaming: ' + data.error);
            });
        };

        // Start the session when socket is ready
        startDeepgramSession();
    }

    stopDeepgramStreaming() {
        // Stop Deepgram streaming
        if (this.socket) {
            this.socket.emit('stop_transcribe_streaming');
        }

        this.stopAudioStreaming();
        this.stopHeartbeatMonitoring();

        this.isStreaming = false;
        this.sessionId = null;

        this.updateStatus('Deepgram streaming stopped', 'ready');
        this.updateButtonState('start');

        console.log('🛑 Deepgram streaming stopped');
    }

    // Audio Processing
    startAudioStreaming() {
        if (this.isStreaming) {
            this.stopAudioStreaming();
        }

        navigator.mediaDevices.getUserMedia({
            audio: {
                sampleRate: this.audioConfig.sampleRate,
                channelCount: this.audioConfig.channelCount,
                echoCancellation: false,
                noiseSuppression: false,
                autoGainControl: false,
                latency: 0.01
            }
        })
        .then(stream => {
            this.mediaStream = stream;

            this.audioContext = new (window.AudioContext || window.webkitAudioContext)({
                sampleRate: this.audioConfig.sampleRate
            });

            const source = this.audioContext.createMediaStreamSource(stream);
            const bufferSize = this.audioConfig.bufferSize;
            this.scriptProcessor = this.audioContext.createScriptProcessor(bufferSize, 1, 1);

            source.connect(this.scriptProcessor);
            this.scriptProcessor.connect(this.audioContext.destination);

            this.scriptProcessor.onaudioprocess = (event) => {
                if (!this.isStreaming) return;

                const inputBuffer = event.inputBuffer;
                const monoChannel = inputBuffer.getChannelData(0);

                const pcmData = new Int16Array(monoChannel.length);
                for (let i = 0; i < monoChannel.length; i++) {
                    pcmData[i] = Math.max(-32768, Math.min(32767, monoChannel[i] * 32768));
                }

                this.sendAudioData(pcmData.buffer);
            };

            this.isStreaming = true;
            this.updateStatus('Audio streaming active');
            console.log('✅ Audio streaming started with ScriptProcessorNode');

        })
        .catch(error => {
            console.error('Error accessing microphone:', error);
            this.updateStatus('Error accessing microphone: ' + error.message);

            if (error.name === 'NotAllowedError') {
                alert('Please allow microphone access to use live transcription.');
            } else if (error.name === 'NotFoundError') {
                alert('No microphone found. Please connect a microphone and try again.');
            } else {
                alert('Microphone error: ' + error.message);
            }
        });
    }

    stopAudioStreaming() {
        // Clean up Deepgram worklet if it exists
        if (this.workletNode) {
            this.workletNode.disconnect();
            this.workletNode = null;
            console.log('✅ AudioWorkletNode disconnected');
        }

        if (this.scriptProcessor) {
            this.scriptProcessor.disconnect();
            this.scriptProcessor = null;
            console.log('✅ ScriptProcessorNode disconnected');
        }

        if (this.audioContext) {
            this.audioContext.close();
            this.audioContext = null;
        }

        if (this.mediaStream) {
            this.mediaStream.getTracks().forEach(track => track.stop());
            this.mediaStream = null;
        }

        this.isStreaming = false;
    }

    sendAudioData(audioBuffer) {
        if (!this.isStreaming || !this.socket) return;

        try {
            const audioData = new Uint8Array(audioBuffer);
            const chunkSize = this.audioConfig.chunkSize;

            for (let i = 0; i < audioData.length; i += chunkSize) {
                const chunk = audioData.slice(i, i + chunkSize);

                if (this.socket && this.socket.connected) {
                    this.socket.emit('stream_audio_data', Array.from(chunk));
                }
            }

        } catch (error) {
            console.error('Error sending audio data:', error);
        }
    }

    async startDeepgramAudioProcessing() {
        // Start Deepgram-specific audio processing with 100ms frames
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                audio: {
                    sampleRate: 16000,
                    channelCount: 1,
                    echoCancellation: true,
                    noiseSuppression: true,
                    autoGainControl: true
                }
            });

            // Initialize audio context
            this.audioContext = new AudioContext({ sampleRate: 16000 });
            await this.audioContext.audioWorklet.addModule('processor.js');

            const source = this.audioContext.createMediaStreamSource(stream);
            this.workletNode = new AudioWorkletNode(this.audioContext, 'pcm-processor');

            // Store stream for cleanup
            this.mediaStream = stream;

            // Audio processing - 100ms frame buffering (optimized for network efficiency)
            // Frame configuration from Deepgram implementation
            const FRAME_SAMPLES = 1600; // 100ms @ 16kHz
            let residual = new Float32Array(0);

            this.workletNode.port.onmessage = (event) => {
                if (!this.isStreaming) return;

                // Append new data to any residual
                const incoming = event.data; // Float32Array mono @ 16kHz
                let merged = new Float32Array(residual.length + incoming.length);
                merged.set(residual, 0);
                merged.set(incoming, residual.length);

                // While we have at least one 100ms frame, slice and send
                let offset = 0;
                while (offset + FRAME_SAMPLES <= merged.length) {
                    const frame = merged.subarray(offset, offset + FRAME_SAMPLES);
                    offset += FRAME_SAMPLES;

                    // Float32 -> Int16 (clamped) without allocations
                    const int16 = new Int16Array(FRAME_SAMPLES);
                    for (let i = 0; i < FRAME_SAMPLES; i++) {
                        const s = Math.max(-1, Math.min(1, frame[i]));
                        int16[i] = s < 0 ? s * 32768 : s * 32767;
                    }

                    // Send raw binary (ArrayBuffer) to Deepgram
                    if (this.socket && this.socket.connected) {
                        this.socket.emit('deepgram_audio_data', int16.buffer);
                    }
                }

                // Keep leftover samples for next callback
                residual = merged.subarray(offset);
            };

            source.connect(this.workletNode);
            // Do not route to speakers (no need for monitoring)

            console.log('✅ Deepgram audio processing started with 100ms frames');

        } catch (error) {
            console.error('Error starting Deepgram audio processing:', error);
            this.updateStatus('Failed to access microphone: ' + error.message, 'error');
            throw error;
        }
    }

    // WebSocket Management
    initializeWebSocket() {
        try {
            this.socket = io({
                transports: ['websocket'],
                upgrade: false,
                rememberUpgrade: false,
                timeout: 10000,
                forceNew: true
            });

            this.socket.on('connect', () => {
                this.updateStatus('Connected to streaming server');
                this.isConnected = true;
            });

            this.socket.on('connect_error', (error) => {
                console.error('WebSocket connection error:', error);
                this.updateStatus('Connection error: ' + error.message);
                this.isConnected = false;
            });

            this.socket.on('disconnect', (reason) => {
                this.updateStatus('Disconnected from server');
                this.isConnected = false;

                if (reason !== 'io client disconnect') {
                    setTimeout(() => {
                        this.initializeWebSocket();
                    }, 2000);
                }
            });

            this.socket.on('transcription_result', (data) => {
                console.log('🎤 Received transcription result:', data);
                this.handleTranscriptionResult(data);
                this.lastTranscriptionTime = Date.now();
            });

            this.socket.on('transcription_error', (data) => {
                this.handleTranscriptionError(data);
            });

            this.socket.on('streaming_started', (data) => {
                this.updateStatus('Streaming started with ' + data.model + ' - analyzing audio for diarization...', 'warning');
                this.startHeartbeatMonitoring();

                setTimeout(() => {
                    this.updateStatus('Diarization analysis complete - speaker detection active', 'recording');
                }, 3000);
            });

            this.socket.on('streaming_stopped', (data) => {
                console.log('Streaming stopped event received:', data);

                if (data.normal_timeout) {
                    this.updateStatus('Connection ended - ready to restart', 'ready');
                } else if (data.error) {
                    this.updateStatus('Streaming stopped due to error', 'error');
                } else {
                    this.updateStatus('Streaming stopped', 'ready');
                }

                this.isStreaming = false;
                this.updateStreamingUI();
                this.stopDurationTimer();
                this.stopHeartbeatMonitoring();
            });

            this.socket.on('audio_chunk_ack', (data) => {
                if (data.success) {
                    if (data.establishing) {
                        this.updateStatus('Establishing session...', 'warning');
                    } else if (data.pending) {
                        this.updateStatus('Processing audio...', 'warning');
                    }
                }
            });

            this.socket.on('pong', (data) => {
                this.lastHeartbeatTime = Date.now();
            });

            // Deepgram-specific event handlers
            this.socket.on('latency', (data) => {
                console.log('📊 Deepgram latency update:', data.latency + 'ms');
                this.updateLatencyMetrics(data.latency);
            });

            this.socket.on('final_latency_stats', (data) => {
                console.log('📈 Final Deepgram latency stats:', data);
                this.updateLatencyDisplay(data);
            });

            this.socket.on('back_pressure', (data) => {
                console.log('⚠️ Deepgram back pressure:', data.message);
                this.updateStatus('Audio processing backed up - adjusting...', 'warning');
            });

            this.socket.on('status', (data) => {
                console.log('📢 Deepgram status:', data.message);
                if (data.message.includes('Speech detected')) {
                    this.updateStatus('Speech detected', 'recording');
                } else if (data.message.includes('Speech ended')) {
                    this.updateStatus('Processing speech...', 'warning');
                }
            });

            this.socket.on('error', (data) => {
                console.error('❌ Deepgram error:', data);
                this.handleTranscriptionError({
                    error: data.message || 'Deepgram processing error',
                    session_id: this.sessionId
                });
            });

        } catch (error) {
            console.error('Error initializing WebSocket:', error);
            this.updateStatus('Error initializing connection: ' + error.message);
        }
    }

    // Transcription Handling
    handleTranscriptionResult(result) {
        if (!result.transcript || !result.transcript.trim()) {
            return;
        }

        const isFinal = result.is_final;
        const transcript = result.transcript.trim();
        const speakerSegments = result.speaker_segments || [];

        console.log(`🎤 Received transcription: isFinal=${isFinal}, text="${transcript}"`);

        if (isFinal) {
            if (this.partialResultElement) {
                this.partialResultElement.remove();
                this.partialResultElement = null;
            }

            // Always pass speaker segments to the message handler
            console.log(`💬 Final result with ${speakerSegments.length} speaker segments: "${transcript}"`);
            this.addWhatsAppStyleMessage(transcript, null, result.timestamp, false, speakerSegments);

        } else {
            if (transcript.trim()) {
                console.log(`🔄 Partial result (showing immediately): "${transcript}"`);
                this.handlePartialResult({
                    transcript,
                    speaker_segments: speakerSegments,
                    timestamp: result.timestamp
                });
            }
        }

        // Handle first word latency
        if (result.first_word_latency_ms && !this.firstWordDetected) {
            this.firstWordDetected = true;
            this.firstWordLatencyMs = result.first_word_latency_ms;
            this.firstWordTimestamp = result.first_word_timestamp;
            this.updateFirstWordLatency();
            console.log(`🚀 First word latency: ${this.firstWordLatencyMs}ms at ${this.firstWordTimestamp}`);
        }

        if (result.latency_ms) {
            this.updateLatencyMetrics(result.latency_ms);
        }
    }

    handlePartialResult(result) {
        const { transcript, speaker_segments } = result;
        const chatMessages = document.getElementById('chatMessages');

        if (!chatMessages) return;

        if (this.partialResultElement) {
            this.partialResultElement.remove();
        }

        if (!transcript || !transcript.trim()) return;

        this.partialResultElement = document.createElement('div');
        this.partialResultElement.className = 'message whatsapp-message partial-result';

        const messageAlignment = 'center';
        const bubbleClass = 'message-bubble-center';
        let speakerLabel = 'Analyzing...';

        // Try to get speaker info for partial results
        let speakerInfo = null;
        if (speaker_segments && speaker_segments.length > 0) {
            speakerInfo = this.handleAWSDiarization(speaker_segments);
        }

        if (speakerInfo) {
            speakerLabel = speakerInfo.displayName;
        }

        this.partialResultElement.style.justifyContent = messageAlignment;

        const messageTime = result.timestamp || this.getCurrentTime();

        let messageContent = '';
        messageContent += `<div class="speaker-label-center">${speakerLabel}</div>`;

        const confidenceIndicator = speakerInfo ?
            `<span class="confidence-indicator">${speakerInfo.source === 'aws' ? 'AWS' : 'Fallback'}</span>` :
            '<span class="confidence-indicator">analyzing...</span>';

        messageContent += `
            <div class="${bubbleClass}">
                <div class="message-text">${transcript} <span class="typing-indicator">
                    <span class="typing-dot"></span>
                    <span class="typing-dot"></span>
                    <span class="typing-dot"></span>
                </span></div>
                <div class="message-meta">
                    <span class="message-time">${messageTime}</span>
                    ${confidenceIndicator}
                </div>
            </div>
        `;

        this.partialResultElement.innerHTML = messageContent;
        chatMessages.appendChild(this.partialResultElement);
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    // Message Display
    addWhatsAppStyleMessage(text, speaker = null, timestamp = null, isPartial = false, speakerSegments = []) {
        if (!text || !text.trim()) return;

        console.log(`🎨 addWhatsAppStyleMessage called with: speaker="${speaker}", text="${text}", isPartial=${isPartial}`);

        const chatMessages = document.getElementById('chatMessages');
        if (!chatMessages) return;

        const messageTime = timestamp || this.getCurrentTime();

        // Check for duplicate messages
        const lastMessage = chatMessages.lastElementChild;
        if (lastMessage) {
            const lastText = lastMessage.querySelector('.message-bubble > div:first-child')?.textContent;
            const lastTime = lastMessage.querySelector('.message-time')?.textContent;

            if (lastText === text && lastTime === messageTime) {
                console.log(`🔄 Skipping duplicate message: "${text}"`);
                return;
            }
        }

        this.messageCount++;
        this.updateMessageCount();

        const messageDiv = document.createElement('div');
        messageDiv.className = 'message whatsapp-message';

        let messageAlignment = 'center';
        let bubbleClass = 'message-bubble-center';
        let speakerLabel = 'Processing...';
        let speakerInfo = null;

        // Try AWS diarization first
        if (speakerSegments && speakerSegments.length > 0) {
            speakerInfo = this.handleAWSDiarization(speakerSegments);
        }

        // If no AWS diarization, try fallback
        if (!speakerInfo) {
            speakerInfo = this.getFallbackSpeakerAssignment(text);
        }

        if (speakerInfo) {
            const { speakerId, displayName, confidence, source } = speakerInfo;

            // Determine message alignment based on speaker
            // Use a consistent algorithm to assign left/right positioning
            const speakerIndex = this.getSpeakerIndex(speakerId);

            if (speakerIndex % 2 === 0) {
                messageAlignment = 'flex-start';
                bubbleClass = 'message-bubble-left';
            } else {
                messageAlignment = 'flex-end';
                bubbleClass = 'message-bubble-right';
            }

            speakerLabel = displayName;
            this.lastSpeakerAssignment = speakerId;

            console.log(`🎤 ${source.toUpperCase()} diarization: ${displayName} (${speakerId}) - confidence: ${confidence}`);

            // Add to conversation context
            this.conversationContext.push({
                text: text,
                speakerId: speakerId,
                displayName: displayName,
                timestamp: Date.now(),
                source: source,
                confidence: confidence
            });

            if (this.conversationContext.length > 20) {
                this.conversationContext.shift();
            }

        } else {
            console.log(`⏳ No speaker assignment available - queuing for processing`);

            const messageId = Date.now() + Math.random();
            this.processingMessages.set(messageId, {
                element: messageDiv,
                text: text,
                timestamp: messageTime,
                createdAt: Date.now()
            });

            setTimeout(() => {
                this.updateProcessingMessage(messageId, 'Waiting for speaker detection...');
            }, 1000);

            setTimeout(() => {
                this.resolveProcessingMessage(messageId);
            }, 3000);
        }

        console.log(`✅ Final assignment: ${speakerLabel} (${messageAlignment})`);

        messageDiv.style.justifyContent = messageAlignment;
        messageDiv.style.marginBottom = '10px';

        if (speakerInfo) {
            messageDiv.classList.add('speaker-message');
            messageDiv.setAttribute('data-speaker', speakerInfo.speakerId);
            messageDiv.setAttribute('data-source', speakerInfo.source);
        }

        let messageContent = '';

        if (messageAlignment === 'center') {
            messageContent += `<div class="speaker-label-center">${speakerLabel}</div>`;
        } else {
            messageContent += `<div class="speaker-label-${messageAlignment === 'flex-start' ? 'left' : 'right'}">${speakerLabel}</div>`;
        }

        const typingIndicator = isPartial ? `<span class="typing-indicator">
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
        </span>` : '';

        const confidenceIndicator = speakerInfo ?
            `<span class="confidence-indicator">${speakerInfo.source === 'aws' ? 'AWS' : 'Fallback'}</span>` : '';

        messageContent += `
            <div class="${bubbleClass}">
                <div class="message-text">${text}${typingIndicator}</div>
                <div class="message-meta">
                    <span class="message-time">${messageTime}</span>
                    ${confidenceIndicator}
                </div>
            </div>
        `;

        messageDiv.innerHTML = messageContent;
        chatMessages.appendChild(messageDiv);
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    getSpeakerIndex(speakerId) {
        // Create a consistent index for speaker positioning
        const speakerIds = Array.from(this.speakerMapping.keys());
        const index = speakerIds.indexOf(speakerId);
        return index !== -1 ? index : speakerIds.length;
    }

    // Diarization Fallback Logic
    resolveProcessingMessage(messageId) {
        const processingData = this.processingMessages.get(messageId);
        if (!processingData) return;

        const { element, text, timestamp } = processingData;

        // Use the new fallback system
        const speakerInfo = this.getFallbackSpeakerAssignment(text);

        if (speakerInfo) {
            const { speakerId, displayName, confidence, source } = speakerInfo;

            // Determine message alignment based on speaker index
            const speakerIndex = this.getSpeakerIndex(speakerId);
            const messageAlignment = speakerIndex % 2 === 0 ? 'flex-start' : 'flex-end';
            const bubbleClass = messageAlignment === 'flex-start' ? 'message-bubble-left' : 'message-bubble-right';

            element.style.justifyContent = messageAlignment;
            element.classList.add('speaker-message');
            element.setAttribute('data-speaker', speakerId);
            element.setAttribute('data-source', source);

            const speakerLabelElement = element.querySelector('.speaker-label-center');
            if (speakerLabelElement) {
                speakerLabelElement.className = `speaker-label-${messageAlignment === 'flex-start' ? 'left' : 'right'}`;
                speakerLabelElement.textContent = displayName;
            }

            const bubbleElement = element.querySelector('.message-bubble-center');
            if (bubbleElement) {
                bubbleElement.className = bubbleClass;
            }

            // Update confidence indicator
            const confidenceElement = element.querySelector('.confidence-indicator');
            if (confidenceElement) {
                confidenceElement.textContent = source === 'aws' ? 'AWS' : 'Fallback';
            }

            this.conversationContext.push({
                text: text,
                speakerId: speakerId,
                displayName: displayName,
                timestamp: Date.now(),
                source: source,
                confidence: confidence,
                fallback: true
            });

            this.lastSpeakerAssignment = speakerId;

            console.log(`🎯 Fallback assigned ${displayName} (${speakerId}) to: "${text}"`);
        } else {
            // If no speaker assignment possible, show as unassigned
            element.style.justifyContent = 'center';
            element.classList.add('unassigned-message');

            const speakerLabelElement = element.querySelector('.speaker-label-center');
            if (speakerLabelElement) {
                speakerLabelElement.textContent = 'Unknown Speaker';
            }

            console.log(`❓ Could not assign speaker to: "${text}"`);
        }

        this.processingMessages.delete(messageId);
    }

    updateProcessingMessage(messageId, status) {
        const processingData = this.processingMessages.get(messageId);
        if (!processingData) return;

        const { element } = processingData;

        const statusElement = element.querySelector('.speaker-label-center');
        if (statusElement) {
            statusElement.textContent = status;
        }

        console.log(`⏳ Updated processing message: ${status}`);
    }

    // AWS Transcribe Diarization Management
    handleAWSDiarization(speakerSegments) {
        if (!speakerSegments || speakerSegments.length === 0) {
            return null;
        }

        const segment = speakerSegments[0];
        const awsSpeakerId = segment.speaker;
        const confidence = segment.confidence || 0.8;

        // Reset diarization timeout since we received speaker data
        this.resetDiarizationTimeout();

        if (awsSpeakerId) {
            console.log(`🔊 AWS Transcribe detected speaker: ${awsSpeakerId} (confidence: ${confidence})`);

            // Consolidate speakers to prevent too many speaker IDs
            const consolidatedSpeakerId = this.consolidateSpeaker(awsSpeakerId);

            // Map consolidated speaker ID to display name if not already mapped
            if (!this.speakerMapping.has(consolidatedSpeakerId)) {
                const displayName = this.generateSpeakerDisplayName(consolidatedSpeakerId);
                this.speakerMapping.set(consolidatedSpeakerId, displayName);
                console.log(`📝 Mapped consolidated speaker ${consolidatedSpeakerId} to display name: ${displayName}`);
            }

            this.awsDiarizationEnabled = true;
            return {
                speakerId: consolidatedSpeakerId,
                displayName: this.speakerMapping.get(consolidatedSpeakerId),
                confidence: confidence,
                source: 'aws',
                originalAwsId: awsSpeakerId
            };
        }

        return null;
    }

    consolidateSpeaker(awsSpeakerId) {
        // If we already have a mapping for this AWS speaker ID, return it
        if (this.speakerConsolidation.has(awsSpeakerId)) {
            return this.speakerConsolidation.get(awsSpeakerId);
        }

        // If we haven't reached the maximum number of consolidated speakers, create a new one
        if (this.consolidatedSpeakerCount < this.maxConsolidatedSpeakers) {
            const consolidatedId = `consolidated_${this.consolidatedSpeakerCount}`;
            this.speakerConsolidation.set(awsSpeakerId, consolidatedId);
            this.consolidatedSpeakerCount++;
            console.log(`🔗 Consolidated AWS speaker ${awsSpeakerId} to ${consolidatedId}`);
            return consolidatedId;
        }

        // If we've reached the maximum, assign to the most recent speaker
        // This helps maintain conversation flow
        if (this.conversationContext.length > 0) {
            const lastMessage = this.conversationContext[this.conversationContext.length - 1];
            const lastSpeakerId = lastMessage.speakerId;

            // If the last speaker was one of our consolidated speakers, use the other one
            if (lastSpeakerId.startsWith('consolidated_')) {
                const lastIndex = parseInt(lastSpeakerId.replace('consolidated_', ''));
                const alternateIndex = lastIndex === 0 ? 1 : 0;
                const alternateId = `consolidated_${alternateIndex}`;

                this.speakerConsolidation.set(awsSpeakerId, alternateId);
                console.log(`🔄 Assigned AWS speaker ${awsSpeakerId} to alternate speaker ${alternateId}`);
                return alternateId;
            }
        }

        // Default to first consolidated speaker
        const defaultId = 'consolidated_0';
        this.speakerConsolidation.set(awsSpeakerId, defaultId);
        console.log(`🔄 Assigned AWS speaker ${awsSpeakerId} to default speaker ${defaultId}`);
        return defaultId;
    }

    generateSpeakerDisplayName(awsSpeakerId) {
        // Handle consolidated speaker IDs
        if (awsSpeakerId.startsWith('consolidated_')) {
            const speakerNum = parseInt(awsSpeakerId.replace('consolidated_', ''));
            return `Speaker ${speakerNum + 1}`;
        }

        // Handle different AWS speaker ID formats
        if (awsSpeakerId.startsWith('spk_')) {
            const speakerNum = parseInt(awsSpeakerId.replace('spk_', ''));
            return `Speaker ${speakerNum + 1}`;
        } else if (awsSpeakerId.match(/^\d+$/)) {
            const speakerNum = parseInt(awsSpeakerId);
            return `Speaker ${speakerNum + 1}`;
        } else {
            // For any other format, use a generic approach
            this.speakerCounter++;
            return `Speaker ${this.speakerCounter}`;
        }
    }

    resetDiarizationTimeout() {
        if (this.diarizationTimeout) {
            clearTimeout(this.diarizationTimeout);
        }

        // Set timeout to detect if AWS diarization stops working
        this.diarizationTimeout = setTimeout(() => {
            if (this.awsDiarizationEnabled) {
                console.log(`⚠️ AWS diarization timeout - no speaker data received for 10 seconds`);
                this.awsDiarizationEnabled = false;
                this.updateStatus('AWS diarization temporarily unavailable - using fallback', 'warning');
            }
        }, 10000); // 10 seconds timeout
    }

    getFallbackSpeakerAssignment(text) {
        // Only use fallback if AWS diarization is not working
        if (this.awsDiarizationEnabled) {
            console.log(`🔄 AWS diarization is working - no fallback needed`);
            return null;
        }

        console.log(`🔄 Using fallback speaker assignment (AWS diarization unavailable)`);

        // Simple round-robin fallback for when AWS diarization fails
        const availableSpeakers = Array.from(this.speakerMapping.values());

        if (availableSpeakers.length === 0) {
            // No speakers detected yet, start with Speaker 1
            this.speakerMapping.set('fallback_1', 'Speaker 1');
            return {
                speakerId: 'fallback_1',
                displayName: 'Speaker 1',
                confidence: 0.5,
                source: 'fallback'
            };
        }

        // Use the last speaker from conversation context, or alternate
        if (this.conversationContext.length > 0) {
            const lastMessage = this.conversationContext[this.conversationContext.length - 1];
            const lastSpeakerId = lastMessage.speakerId;

            // Find next speaker in rotation
            const currentIndex = availableSpeakers.findIndex(name =>
                this.speakerMapping.get(lastSpeakerId) === name
            );

            if (currentIndex !== -1) {
                const nextIndex = (currentIndex + 1) % availableSpeakers.length;
                const nextSpeakerName = availableSpeakers[nextIndex];

                // Find the speaker ID for this display name
                for (const [id, name] of this.speakerMapping.entries()) {
                    if (name === nextSpeakerName) {
                        return {
                            speakerId: id,
                            displayName: name,
                            confidence: 0.5,
                            source: 'fallback'
                        };
                    }
                }
            }
        }

        // Default to first available speaker
        const firstSpeakerName = availableSpeakers[0];
        for (const [id, name] of this.speakerMapping.entries()) {
            if (name === firstSpeakerName) {
                return {
                    speakerId: id,
                    displayName: name,
                    confidence: 0.5,
                    source: 'fallback'
                };
            }
        }

        return null;
    }

    resolveAllProcessingMessages() {
        console.log(`🔄 Resolving ${this.processingMessages.size} remaining processing messages...`);

        for (const [messageId, processingData] of this.processingMessages) {
            this.resolveProcessingMessage(messageId);
        }

        this.processingMessages.clear();
    }

    // Utility Methods
    async testMicrophoneAccess() {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                audio: {
                    sampleRate: 16000,
                    channelCount: 2
                }
            });

            stream.getTracks().forEach(track => track.stop());
            return true;
        } catch (error) {
            console.error('Microphone test failed:', error);
            return false;
        }
    }

    selectAWSTranscribe() {
        const modelSelect = document.getElementById('modelSelect');
        if (modelSelect) {
            modelSelect.value = 'AWS Transcribe';
        }
    }

    setMaxSpeakers(maxSpeakers) {
        this.maxConsolidatedSpeakers = Math.max(1, Math.min(5, maxSpeakers)); // Limit between 1-5
        console.log(`🎯 Set maximum speakers to: ${this.maxConsolidatedSpeakers}`);

        // Reset consolidation if we're reducing the number of speakers
        if (this.consolidatedSpeakerCount > this.maxConsolidatedSpeakers) {
            this.speakerConsolidation.clear();
            this.consolidatedSpeakerCount = 0;
            console.log(`🔄 Reset speaker consolidation due to new max speakers limit`);
        }
    }

    getSpeakerStatistics() {
        return {
            maxSpeakers: this.maxConsolidatedSpeakers,
            currentSpeakers: this.consolidatedSpeakerCount,
            awsSpeakerMappings: Object.fromEntries(this.speakerConsolidation),
            displayNames: Object.fromEntries(this.speakerMapping),
            conversationLength: this.conversationContext.length
        };
    }

    getCurrentTime() {
        return new Date().toLocaleTimeString('en-US', {
            hour: '2-digit',
            minute: '2-digit',
            hour12: false
        });
    }

    // UI Management
    updateStreamingUI() {
        const startBtn = document.getElementById('startStreamingBtn');
        const stopBtn = document.getElementById('stopStreamingBtn');

        if (this.isStreaming) {
            if (startBtn) startBtn.style.display = 'none';
            if (stopBtn) stopBtn.style.display = 'flex';
        } else {
            if (startBtn) startBtn.style.display = 'flex';
            if (stopBtn) stopBtn.style.display = 'none';
        }
    }

    updateStatus(status, type = 'ready') {
        const statusElement = document.getElementById('streamingStatus');
        if (statusElement) {
            statusElement.textContent = status;
            statusElement.className = `status-indicator ${type}`;
        }
    }

    updateButtonState(state) {
        const startBtn = document.getElementById('startStreamingBtn');
        const stopBtn = document.getElementById('stopStreamingBtn');

        if (state === 'stop') {
            if (startBtn) startBtn.style.display = 'none';
            if (stopBtn) stopBtn.style.display = 'flex';
        } else if (state === 'start') {
            if (startBtn) startBtn.style.display = 'flex';
            if (stopBtn) stopBtn.style.display = 'none';
        }
    }

    updateMessageCount() {
        const countElement = document.getElementById('messageCount');
        if (countElement) {
            countElement.textContent = this.messageCount;
        }
    }

    updateLatencyMetrics(latency) {
        if (latency && !isNaN(latency)) {
            this.latencyValues.push(latency);

            if (this.latencyValues.length > 10) {
                this.latencyValues.shift();
            }

            const averageLatency = this.latencyValues.reduce((sum, val) => sum + val, 0) / this.latencyValues.length;

            const latencyElement = document.getElementById('latencyLevel');
            if (latencyElement) {
                latencyElement.textContent = `${Math.round(averageLatency)}ms avg`;

                if (averageLatency < 500) {
                    latencyElement.style.color = '#28a745';
                } else if (averageLatency < 1000) {
                    latencyElement.style.color = '#ffc107';
                } else {
                    latencyElement.style.color = '#dc3545';
                }
            }
        } else {
            // Handle reset case
            const latencyElement = document.getElementById('latencyLevel');
            if (latencyElement && this.latencyValues.length === 0) {
                latencyElement.textContent = '--';
                latencyElement.style.color = '#6c757d'; // Gray for no data
            }
        }
    }

    updateLatencyDisplay(stats) {
        const latencyElement = document.getElementById('latencyLevel');
        if (latencyElement) {
            if (stats.measured_words > 0) {
                const avgLatency = stats.avg_latency_ms;
                latencyElement.textContent = `${Math.round(avgLatency)}ms avg`;

                if (avgLatency < 500) {
                    latencyElement.style.color = '#28a745';
                } else if (avgLatency < 1000) {
                    latencyElement.style.color = '#ffc107';
                } else {
                    latencyElement.style.color = '#dc3545';
                }
            } else {
                latencyElement.textContent = '--';
                latencyElement.style.color = '#6c757d';
            }
        }
    }

    updateFirstWordLatency() {
        const firstWordElement = document.getElementById('firstWordLatency');
        if (firstWordElement) {
            if (this.firstWordLatencyMs) {
                firstWordElement.textContent = `${this.firstWordLatencyMs}ms`;

                // Color coding for first word latency
                if (this.firstWordLatencyMs < 500) {
                    firstWordElement.style.color = '#28a745'; // Green - Excellent
                } else if (this.firstWordLatencyMs < 1000) {
                    firstWordElement.style.color = '#ffc107'; // Yellow - Good
                } else {
                    firstWordElement.style.color = '#dc3545'; // Red - Poor
                }
            } else {
                firstWordElement.textContent = '--';
                firstWordElement.style.color = '#6c757d'; // Gray for no data
            }
        }
    }

    // Timer Management
    startDurationTimer() {
        this.durationInterval = setInterval(() => {
            this.updateDuration();
        }, 1000);
    }

    stopDurationTimer() {
        if (this.durationInterval) {
            clearInterval(this.durationInterval);
            this.durationInterval = null;
        }
    }

    updateDuration() {
        if (!this.streamStartTime) return;

        const elapsed = Date.now() - this.streamStartTime;
        const minutes = Math.floor(elapsed / 60000);
        const seconds = Math.floor((elapsed % 60000) / 1000);

        const durationElement = document.getElementById('streamingDuration');
        if (durationElement) {
            durationElement.textContent = `${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
        }
    }

    // Heartbeat Management
    startHeartbeatMonitoring() {
        if (this.heartbeatInterval) {
            clearInterval(this.heartbeatInterval);
        }

        this.heartbeatInterval = setInterval(() => {
            if (this.socket && this.isStreaming) {
                this.socket.emit('ping');
                this.lastHeartbeatTime = Date.now();
            }
        }, 5000);
    }

    stopHeartbeatMonitoring() {
        if (this.heartbeatInterval) {
            clearInterval(this.heartbeatInterval);
            this.heartbeatInterval = null;
        }
    }

    // AssemblyAI Polling Methods
    startAssemblyAIResultsPolling() {
        if (this.assemblyaiResultsPollingInterval) {
            clearInterval(this.assemblyaiResultsPollingInterval);
        }

        this.assemblyaiResultsPollingInterval = setInterval(async () => {
            if (!this.isStreaming || !this.sessionId) {
                clearInterval(this.assemblyaiResultsPollingInterval);
                return;
            }

            try {
                const response = await fetch('/get_streaming_results', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        session_id: this.sessionId
                    })
                });

                const data = await response.json();

                if (data.success && data.results) {
                    data.results.forEach(result => {
                        switch (result.type) {
                            case 'begin':
                                break;
                            case 'turn':
                                if (result.transcript && result.transcript.trim()) {
                                    this.handleAssemblyAITranscript(result.transcript, result.end_of_turn);
                                }
                                break;
                            case 'terminated':
                                this.addMessage(`Session ended. Processed ${result.audio_duration_seconds} seconds of audio.`, 'system');
                                break;
                            case 'error':
                                this.addMessage(`Error: ${result.error}`, 'error');
                                break;
                        }
                    });
                }
            } catch (error) {
                console.error('Error polling AssemblyAI results:', error);
            }
        }, 500);
    }

    startAssemblyAILatencyPolling() {
        if (this.assemblyaiLatencyPollingInterval) {
            clearInterval(this.assemblyaiLatencyPollingInterval);
        }

        this.assemblyaiLatencyPollingInterval = setInterval(async () => {
            if (!this.isStreaming || !this.sessionId) {
                clearInterval(this.assemblyaiLatencyPollingInterval);
                return;
            }

            try {
                const response = await fetch('/get_streaming_latency', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        session_id: this.sessionId
                    })
                });

                const data = await response.json();

                if (data.success && data.latency_stats) {
                    this.updateLatencyDisplay(data.latency_stats);
                }
            } catch (error) {
                console.error('Error polling AssemblyAI latency:', error);
            }
        }, 1000);
    }

    handleAssemblyAITranscript(transcript, isEndOfTurn) {
        if (!transcript || !transcript.trim()) return;

        // Calculate first word latency
        if (!this.firstWordDetected && transcript.trim()) {
            this.firstWordDetected = true;
            const currentTime = Date.now();
            this.firstWordLatencyMs = currentTime - this.streamStartTime;
            this.firstWordTimestamp = new Date().toLocaleTimeString();
            this.updateFirstWordLatency();
            console.log(`🚀 AssemblyAI First word detected! Latency: ${this.firstWordLatencyMs}ms at ${this.firstWordTimestamp}`);
        }

        // Update last transcription time
        this.lastTranscriptionTime = Date.now();

        // Add message to chat
        const messageType = isEndOfTurn ? 'final' : 'partial';

        // If this is a final result (end of turn), remove all previous partial messages
        if (isEndOfTurn) {
            this.removeAssemblyAIPartialMessages();
        }

        this.addMessage(transcript, messageType);

        // Update message count only for final messages
        if (isEndOfTurn) {
            this.messageCount++;
            this.updateMessageCount();
        }

        console.log(`🎤 AssemblyAI ${messageType.toUpperCase()}: ${transcript}`);
    }

    removeAssemblyAIPartialMessages() {
        const chatMessages = document.getElementById('chatMessages');
        if (!chatMessages) return;

        // Find and remove all AssemblyAI messages (partial and previous final ones)
        const assemblyAIMessages = chatMessages.querySelectorAll('.message.whatsapp-message');
        let removedCount = 0;

        assemblyAIMessages.forEach(message => {
            // Check if this is an AssemblyAI message by looking for:
            // 1. "AssemblyAI Processing..." in speaker label (partial messages)
            // 2. "AssemblyAI" in speaker label (final messages)
            // 3. data-source="assemblyai" attribute
            const speakerLabel = message.querySelector('.speaker-label-center, .speaker-label-left, .speaker-label-right');
            const isAssemblyAIMessage = message.hasAttribute('data-source') && message.getAttribute('data-source') === 'assemblyai';
            const hasAssemblyAILabel = speakerLabel && (
                speakerLabel.textContent.includes('AssemblyAI Processing') ||
                speakerLabel.textContent.trim() === 'AssemblyAI'
            );

            if (isAssemblyAIMessage || hasAssemblyAILabel) {
                message.remove();
                removedCount++;
            }
        });

        if (removedCount > 0) {
            console.log(`🧹 Removed ${removedCount} AssemblyAI messages before final result`);
        }
    }

    addMessage(text, type = 'final') {
        if (!text || !text.trim()) return;

        const chatMessages = document.getElementById('chatMessages');
        if (!chatMessages) return;

        const messageDiv = document.createElement('div');
        messageDiv.className = 'message whatsapp-message';

        // Mark AssemblyAI messages with data attribute for easier cleanup
        messageDiv.setAttribute('data-source', 'assemblyai');

        const messageTime = this.getCurrentTime();
        let messageContent = '';

        if (type === 'partial') {
            messageDiv.style.justifyContent = 'center';
            messageContent = `
                <div class="speaker-label-center">AssemblyAI Processing...</div>
                <div class="message-bubble-center">
                    <div class="message-text">${text} <span class="typing-indicator">
                        <span class="typing-dot"></span>
                        <span class="typing-dot"></span>
                        <span class="typing-dot"></span>
                    </span></div>
                    <div class="message-meta">
                        <span class="message-time">${messageTime}</span>
                        <span class="confidence-indicator">AssemblyAI</span>
                    </div>
                </div>
            `;
        } else {
            // Final message - alternate between left and right
            const finalMessages = chatMessages.querySelectorAll('.message[data-source="assemblyai"]');
            const finalMessageCount = Array.from(finalMessages).filter(msg => {
                const label = msg.querySelector('.speaker-label-center, .speaker-label-left, .speaker-label-right');
                return label && label.textContent.trim() === 'AssemblyAI';
            }).length;

            const isEven = finalMessageCount % 2 === 0;

            if (isEven) {
                messageDiv.style.justifyContent = 'flex-start';
                messageContent = `
                    <div class="speaker-label-left">AssemblyAI</div>
                    <div class="message-bubble-left">
                        <div class="message-text">${text}</div>
                        <div class="message-meta">
                            <span class="message-time">${messageTime}</span>
                            <span class="confidence-indicator">AssemblyAI</span>
                        </div>
                    </div>
                `;
            } else {
                messageDiv.style.justifyContent = 'flex-end';
                messageContent = `
                    <div class="speaker-label-right">AssemblyAI</div>
                    <div class="message-bubble-right">
                        <div class="message-text">${text}</div>
                        <div class="message-meta">
                            <span class="message-time">${messageTime}</span>
                            <span class="confidence-indicator">AssemblyAI</span>
                        </div>
                    </div>
                `;
            }
        }

        messageDiv.innerHTML = messageContent;
        chatMessages.appendChild(messageDiv);
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    checkConnectionHealth() {
        if (!this.isStreaming) return;

        const now = Date.now();
        const timeSinceLastTranscription = now - (this.lastTranscriptionTime || now);

        if (timeSinceLastTranscription > 15000) {
            if (this.socket && this.socket.connected) {
                this.socket.emit('ping', {}, (response) => {
                    if (!response) {
                        this.restartStreaming();
                    }
                });
            } else {
                this.restartStreaming();
            }
        }
    }

    // Performance Monitoring
    startPerformanceMonitoring() {
        this.performanceMonitor = setInterval(() => {
            this.logPerformanceMetrics();
        }, 30000);
    }

    stopPerformanceMonitoring() {
        if (this.performanceMonitor) {
            clearInterval(this.performanceMonitor);
            this.performanceMonitor = null;
        }
    }

    logPerformanceMetrics() {
        const latencyStats = this.latencyValues.length > 0 ? {
            avgLatency: this.latencyValues.reduce((sum, val) => sum + val, 0) / this.latencyValues.length,
            minLatency: Math.min(...this.latencyValues),
            maxLatency: Math.max(...this.latencyValues),
            latencyCount: this.latencyValues.length
        } : { avgLatency: 0, minLatency: 0, maxLatency: 0, latencyCount: 0 };

        console.log('Performance Metrics:', {
            latency: latencyStats,
            audioConfig: this.audioConfig
        });
    }

    // Error Handling
    handleTranscriptionError(error) {
        console.error('Transcription error:', error);

        const isNormalTimeout = error.is_normal_timeout === true;

        if (isNormalTimeout) {
            console.log('Normal timeout detected - not treating as error');
            this.updateStatus('Connection ended - ready to restart', 'ready');
            this.isStreaming = false;
            this.updateStreamingUI();
            return;
        }

        if (error.error) {
            if (error.error.includes('timeout') || error.error.includes('15 seconds') || error.error.includes('no new audio was received') || error.error.includes('no audio received')) {
                console.log('Connection timed out - this is normal when no audio is received');
                this.updateStatus('Connection ended - ready to restart', 'ready');
                this.isStreaming = false;
                this.updateStreamingUI();
            } else if (error.error.includes('amazon-transcribe SDK not installed')) {
                console.error('AWS Transcribe SDK not available on server');
                this.updateStatus('Server Error: AWS Transcribe not available', 'error');
                this.isStreaming = false;
                this.updateStreamingUI();
            } else if (error.error.includes('Session not found')) {
                console.error('Session not found - restarting connection');
                this.updateStatus('Session expired - reconnecting...', 'warning');
                this.restartStreaming();
            } else if (error.error.includes('Failed to fetch') || error.error.includes('NetworkError')) {
                console.error('Network error - attempting reconnection');
                this.updateStatus('Network error - reconnecting...', 'warning');
                this.restartStreaming();
            } else {
                console.error('Transcription error:', error.error);
                this.updateStatus('Error: ' + error.error, 'error');

                if (this.isStreaming) {
                    setTimeout(() => {
                        if (this.isStreaming) {
                            console.log('Attempting to reconnect after error...');
                            this.restartStreaming();
                        }
                    }, 2000);
                }
            }
        } else {
            console.error('Unknown transcription error:', error);
            this.updateStatus('Unknown error occurred', 'error');
        }
    }

    // Reconnection Logic
    async restartStreaming() {
        try {
            this.updateStatus('Reconnecting...', 'warning');

            const wasStreaming = this.isStreaming;
            await this.stopStreaming();

            await new Promise(resolve => setTimeout(resolve, 500));

            if (!this.socket || !this.socket.connected) {
                this.initializeWebSocket();
                await new Promise(resolve => setTimeout(resolve, 1000));
            }

            if (wasStreaming) {
                await this.startStreaming();
            }
        } catch (error) {
            console.error('Error restarting streaming:', error);
            this.updateStatus('Reconnection failed', 'error');

            setTimeout(async () => {
                if (this.isStreaming) {
                    try {
                        await this.restartStreaming();
                    } catch (retryError) {
                        console.error('Second reconnection attempt failed:', retryError);
                        this.updateStatus('Connection failed - please restart manually', 'error');
                        this.isStreaming = false;
                        this.updateStreamingUI();
                    }
                }
            }, 3000);
        }
    }

    // Transcription Control
    async startTranscription() {
        try {
            if (this.isStreaming) {
                await this.stopStreaming();
            }

            this.selectAWSTranscribe();

            this.socket.emit('start_transcribe_streaming', {
                model: this.selectedModel
            });

            await new Promise((resolve, reject) => {
                this.socket.once('streaming_started', (data) => {
                    this.sessionId = data.session_id;
                    resolve(data);
                });
                this.socket.once('transcription_error', (data) => {
                    reject(new Error(data.error));
                });
                setTimeout(() => reject(new Error('Streaming start timeout')), 10000);
            });

            this.isStreaming = true;
            this.streamStartTime = Date.now();
            this.messageCount = 0;
            this.latencyValues = [];

            this.updateStreamingUI();
            this.startDurationTimer();
            this.updateStatus('Recording with AWS Transcribe', 'recording');

            this.startAudioStreaming();
            this.startPerformanceMonitoring();
        } catch (error) {
            console.error('Error starting transcription:', error);
            this.updateStatus('Error: ' + error.message, 'error');
            alert('Failed to start transcription: ' + error.message);
        }
    }

    // UI Event Handlers
    async handleStartButtonClick() {
        try {
            // Check if a streaming service is selected
            const streamingServiceSelect = document.getElementById('streamingService');
            if (!streamingServiceSelect || !streamingServiceSelect.value) {
                this.updateStatus('Please select a streaming service first', 'error');
                return;
            }

            this.selectedModel = streamingServiceSelect.value;
            console.log('🚀 Starting streaming with selected service:', this.selectedModel);

            if (!this.isStreaming) {
                await this.startStreaming();
            } else {
                console.log('⚠️ Already streaming');
            }
        } catch (error) {
            console.error('Error in start button handler:', error);
            this.updateStatus('Failed to start streaming: ' + error.message, 'error');
        }
    }

    async handleStopButtonClick() {
        try {
            await this.stopStreaming();

            const startButton = document.querySelector('.start-streaming-btn');
            if (startButton) {
                startButton.textContent = 'Start AWS Transcribe';
            }

        } catch (error) {
            console.error('Error in stop button handler:', error);
        }
    }

    clearChat() {
        const chatMessages = document.getElementById('chatMessages');
        if (chatMessages) {
            chatMessages.innerHTML = '';
        }
        this.messageCount = 0;
        this.updateMessageCount();

        if (this.partialResultElement) {
            this.partialResultElement.remove();
            this.partialResultElement = null;
        }

        this.latencyValues = [];
        const latencyElement = document.getElementById('latencyLevel');
        if (latencyElement) {
            latencyElement.textContent = '--';
        }

        // Reset first word latency
        this.firstWordDetected = false;
        this.firstWordLatencyMs = null;
        this.firstWordTimestamp = null;
        this.updateFirstWordLatency();

        // Reset diarization state
        this.conversationContext = [];
        this.lastSpeakerAssignment = null;
        this.speakerMapping.clear();
        this.speakerCounter = 0;
        this.awsDiarizationEnabled = true;
        this.speakerConsolidation.clear();
        this.consolidatedSpeakerCount = 0;

        if (this.diarizationTimeout) {
            clearTimeout(this.diarizationTimeout);
            this.diarizationTimeout = null;
        }

        this.processingMessages.clear();
    }

    handleSpeakerToggle() {
        const showSpeakers = document.getElementById('showSpeakers')?.checked ?? true;
        const chatMessages = document.getElementById('chatMessages');

        if (chatMessages) {
            const speakerLabels = chatMessages.querySelectorAll('.speaker-label-left, .speaker-label-right');
            speakerLabels.forEach(label => {
                label.style.display = showSpeakers ? 'block' : 'none';
            });
        }
    }

    // Legacy compatibility
    addMessage(text, confidence = null, speaker = null) {
        this.addWhatsAppStyleMessage(text, speaker);
    }
}

// Initialize streaming handler when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.streamingHandler = new StreamingHandler();
});
