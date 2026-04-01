// Transcription handling module

class TranscriptionHandler {
    constructor() {
        this.initializeEventListeners();
    }

    initializeEventListeners() {
        // Form submission
        const form = document.getElementById('transcribeForm');
        if (form) {
            form.addEventListener('submit', (e) => {
                console.log('Form submitted');
                e.preventDefault();
                this.handleTranscription();
            });
        } else {
            console.error('Transcribe form not found');
        }

        // Test button
        const testButton = document.getElementById('testButton');
        if (testButton) {
            testButton.addEventListener('click', () => {
                console.log('Test button clicked');
                this.testConnection();
            });
        }
    }

    async testConnection() {
        try {
            console.log('Testing server connection...');
            const response = await fetch('/health');
            console.log('Test response:', response.status, response.statusText);

            if (response.ok) {
                const data = await response.json();
                console.log('Test data:', data);
                alert('Server connection successful! Status: ' + data.status);
            } else {
                alert('Server connection failed! Status: ' + response.status);
            }
        } catch (error) {
            console.error('Test connection error:', error);
            alert('Connection test failed: ' + error.message);
        }
    }

    async handleTranscription() {
        // Validate files
        if (!window.fileUploadHandler.validateFiles()) {
            return;
        }

        // Check server connectivity first
        try {
            console.log('Checking server health...');
            const healthResponse = await fetch('/health');
            console.log('Health response:', healthResponse.status, healthResponse.statusText);
            if (!healthResponse.ok) {
                throw new Error('Server health check failed');
            }
            console.log('Server is healthy');
        } catch (error) {
            console.error('Server connectivity error:', error);
            handleApiError(new Error('Cannot connect to server. Please ensure the Flask server is running on http://localhost:5000'));
            return;
        }

        // Get form data
        const formData = window.fileUploadHandler.getFormData();

        // Show loading and hide previous results
        showLoading();
        hideResults();
        hideAccuracyMetrics();

        try {
            console.log('Sending transcription request...');
            const response = await fetch('/transcribe', {
                method: 'POST',
                body: formData
            });

            console.log('Response received:', response.status, response.statusText);

            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status} - ${response.statusText}`);
            }

            const data = await response.json();
            console.log('Data received:', data);

            if (data.error) {
                throw new Error(data.error);
            }

            this.displayResults(data);

        } catch (error) {
            console.error('Transcription error:', error);
            if (error.name === 'TypeError' && error.message.includes('Failed to fetch')) {
                handleApiError(new Error('Server is not responding. Please check if the Flask server is running on http://localhost:5000'));
            } else {
                handleApiError(error);
            }
        } finally {
            hideLoading();
        }
    }

    displayResults(data) {
        // Display results with null checks
        const selectedModelName = document.getElementById('selectedModelName');
        if (selectedModelName) {
            selectedModelName.textContent = data.model;
        }

        // Display the ground truth content from server response (handles all file formats)
        const groundTruthText = document.getElementById('groundTruthText');
        if (groundTruthText) {
            groundTruthText.textContent = data.ground_truth_display;
        }

        const transcriptionText = document.getElementById('transcriptionText');
        if (transcriptionText) {
            transcriptionText.textContent = data.transcript;
        }

        // Update the dynamic panels
        const leftPanelText = document.getElementById('leftPanelText');
        if (leftPanelText) {
            leftPanelText.textContent = data.ground_truth_display;
        }

        const rightPanelText = document.getElementById('rightPanelText');
        if (rightPanelText) {
            rightPanelText.textContent = data.transcript;
        }

        // Display accuracy metrics
        const accuracyValue = document.getElementById('accuracyValue');
        if (accuracyValue) {
            accuracyValue.textContent = data.accuracy + '%';
        }

        const werValue = document.getElementById('werValue');
        if (werValue) {
            werValue.textContent = data.wer + '%';
        }

        // Store data for summary handler
        if (window.summaryHandler) {
            window.summaryHandler.storeTranscriptionData(data);
        }

        // Store data for evidence mapping handler
        if (window.evidenceMappingHandler) {
            window.evidenceMappingHandler.storeEvidenceData(data, data.summary || '');
            // Store HealthScribe evidence mapping if available
            if (data.evidence_mapping) {
                window.evidenceMappingHandler.storeHealthScribeEvidenceMapping(data.evidence_mapping);
            }
        }

        // Enable summary button for ALL transcriptions (not just HealthScribe)
        if (window.summaryHandler) {
            window.summaryHandler.enableSummaryButton();
        }

        // Show evidence mapping button if HealthScribe was used
        const resultsActions = document.getElementById('resultsActions');
        if (resultsActions && data.model === 'HealthScribe') {
            resultsActions.style.display = 'flex';
        }

        // Show results and metrics
        showAccuracyMetrics();
        showResults();
    }

    // Method to handle different transcription models
    getModelInfo(modelName) {
        const modelInfo = {
            "Whisper": "SageMaker Whisper endpoint (OpenAI Whisper deployed on AWS)",
            "AWS Transcribe": "AWS Standard transcription service",
            "HealthScribe": "AWS Medical Scribe service with speaker diarization",
            "Medical Transcribe": "AWS Medical transcription service",
            "AssemblyAI": "AssemblyAI SLAM-1 model with speaker diarization",
            "Deepgram": "Deepgram Nova-3 model with speaker diarization",
            "Gemini": "Google Gemini 2.5 Flash model with speaker diarization"
        };
        return modelInfo[modelName] || "Unknown model";
    }

    // Method to format transcription results
    formatTranscriptionResult(transcript, modelName) {
        return {
            transcript: transcript,
            model: modelName,
            modelInfo: this.getModelInfo(modelName),
            timestamp: new Date().toISOString()
        };
    }
}

// Initialize transcription handler when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.transcriptionHandler = new TranscriptionHandler();
});
