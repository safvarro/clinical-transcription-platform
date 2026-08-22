// Mode selector handling module

class ModeSelector {
    constructor() {
        this.currentMode = 'single';
        this.initializeEventListeners();
        // Ensure Model Configuration is visible by default
        this.ensureModelConfigVisible();
    }

    ensureModelConfigVisible() {
        const modelSelect = document.getElementById('modelSelect');
        const modelConfigSection = modelSelect ? modelSelect.closest('.sidebar-section') : null;
        const streamingServiceSelect = document.getElementById('streamingService');
        const streamingServiceSection = document.getElementById('streamingServiceSection');

        // Ensure Model Configuration is visible by default (single file mode)
        if (modelConfigSection) {
            modelConfigSection.style.display = 'block';
            console.log('✅ Model Configuration section made visible');
        }

        // Ensure Streaming Service is hidden by default
        if (streamingServiceSection) {
            streamingServiceSection.style.display = 'none';
            console.log('✅ Streaming Service section hidden by default');
        }

        if (modelSelect) {
            // Explicitly set to empty value to show placeholder
            modelSelect.value = '';
            // Force a refresh of the dropdown display
            modelSelect.selectedIndex = 0;

            console.log('✅ Model select dropdown found:', modelSelect.value);
            console.log('✅ Selected index:', modelSelect.selectedIndex);
            console.log('✅ Available options:', Array.from(modelSelect.options).map(opt => opt.text));
            console.log('✅ Current display text:', modelSelect.options[modelSelect.selectedIndex].text);
        }

        if (streamingServiceSelect) {
            // Initialize streaming service dropdown
            streamingServiceSelect.value = '';
            streamingServiceSelect.selectedIndex = 0;
            console.log('✅ Streaming service dropdown initialized');
        }
    }

    initializeEventListeners() {
        const modeButtons = document.querySelectorAll('.mode-button');

        modeButtons.forEach(button => {
            button.addEventListener('click', (e) => {
                e.preventDefault();
                this.handleModeSelection(button);
            });
        });
    }

    handleModeSelection(clickedButton) {
        // Check if button is disabled
        if (clickedButton.classList.contains('disabled') || clickedButton.hasAttribute('disabled')) {
            return; // Don't allow interaction with disabled buttons
        }

        // Remove active class from all buttons
        const modeButtons = document.querySelectorAll('.mode-button');
        modeButtons.forEach(btn => {
            btn.classList.remove('active');
        });

        // Add active class to clicked button
        clickedButton.classList.add('active');

        // Handle different modes
        const mode = clickedButton.getAttribute('data-mode');
        this.currentMode = mode;
        console.log('Selected mode:', mode);

        // Special handling for Single File mode
        if (mode === 'single') {
            console.log('Returning to home page - Single File upload mode');
        }

        // Update UI based on selected mode
        this.updateUIForMode(mode);
    }

    updateUIForMode(mode) {
        const uploadContainer = document.querySelector('.upload-container');
        const uploadTitle = document.querySelector('.upload-title');
        const streamingModule = document.getElementById('streamingModule');
        const sidebar = document.querySelector('.sidebar');
        const modelSelect = document.getElementById('modelSelect');
        const modelConfigSection = modelSelect ? modelSelect.closest('.sidebar-section') : null;
        const streamingServiceSection = document.getElementById('streamingServiceSection');

        // Hide streaming module by default
        if (streamingModule) {
            streamingModule.style.display = 'none';
        }

        // Show/hide sidebar sections based on mode
        if (mode === 'single') {
            // Show Model Configuration, hide Streaming Service
            if (modelConfigSection) {
                modelConfigSection.style.display = 'block';
            }
            if (streamingServiceSection) {
                streamingServiceSection.style.display = 'none';
            }
        } else if (mode === 'streaming') {
            // Hide Model Configuration, show Streaming Service
            if (modelConfigSection) {
                modelConfigSection.style.display = 'none';
            }
            if (streamingServiceSection) {
                streamingServiceSection.style.display = 'block';
            }
        } else {
            // For other modes, hide both
            if (modelConfigSection) {
                modelConfigSection.style.display = 'none';
            }
            if (streamingServiceSection) {
                streamingServiceSection.style.display = 'none';
            }
        }

        switch(mode) {
            case 'single':
                uploadTitle.textContent = 'Upload Files';
                this.enableSingleFileMode();
                break;
            case 'batch':
                uploadTitle.textContent = 'Batch Upload';
                this.handleBatchMode();
                break;
            case 'multiple':
                uploadTitle.textContent = 'Multiple Files Upload';
                this.handleMultipleMode();
                break;
            case 'streaming':
                uploadTitle.textContent = 'Live Streaming';
                this.handleStreamingMode();
                break;
        }
    }

    enableSingleFileMode() {
        // Show upload container and hide streaming module
        const uploadContainer = document.querySelector('.upload-container');
        const streamingModule = document.getElementById('streamingModule');
        const resultsSection = document.getElementById('results');

        if (uploadContainer) {
            uploadContainer.style.display = 'block';
        }

        if (streamingModule) {
            streamingModule.style.display = 'none';
        }

        if (resultsSection) {
            resultsSection.style.display = 'none'; // Hide results when returning to upload
        }

        // Reset to single file functionality
        const uploadGrid = document.querySelector('.upload-grid');
        if (uploadGrid) {
            uploadGrid.style.gridTemplateColumns = '1fr 1fr';
        }

        // Ensure both file inputs are visible and enabled
        const groundTruthFile = document.getElementById('groundTruthFile');
        const audioFile = document.getElementById('audioFile');

        if (groundTruthFile) {
            groundTruthFile.disabled = false;
        }

        if (audioFile) {
            audioFile.disabled = false;
        }

        // Clear any existing file selections
        this.clearFileSelections();

        // Reset upload title
        const uploadTitle = document.querySelector('.upload-title');
        if (uploadTitle) {
            uploadTitle.textContent = 'Upload Files';
        }

        console.log('Returned to Single File upload mode');
    }

    handleBatchMode() {
        // Show notification that batch mode is not ready
        alert('Batch processing will be available soon!');
        // Reset to single mode since batch is not ready
        this.resetToSingleMode();
    }

    handleMultipleMode() {
        // Show notification that multiple mode is not ready
        alert('Multiple file processing will be available soon!');
        // Reset to single mode since multiple is not ready
        this.resetToSingleMode();
    }

    handleStreamingMode() {
        // Hide upload container and show streaming module
        const uploadContainer = document.querySelector('.upload-container');
        const streamingModule = document.getElementById('streamingModule');
        const resultsSection = document.getElementById('results');

        if (uploadContainer) {
            uploadContainer.style.display = 'none';
        }

        if (resultsSection) {
            resultsSection.style.display = 'none';
        }

        if (streamingModule) {
            streamingModule.style.display = 'flex';
        }

        // Reset streaming service dropdown in sidebar to default
        const streamingServiceSelect = document.getElementById('streamingService');
        if (streamingServiceSelect) {
            streamingServiceSelect.value = '';
        }

        // Initialize streaming handler if not already done
        if (!window.streamingHandler) {
            window.streamingHandler = new StreamingHandler();
        }

        console.log('Streaming mode activated - please select a streaming service from the sidebar');
    }

    resetToSingleMode() {
        // Use the same logic as enableSingleFileMode
        this.enableSingleFileMode();

        // Reset summary mode if active
        if (window.summaryHandler) {
            window.summaryHandler.resetToNormalMode();
        }

        // Reset evidence mapping mode if active
        if (window.evidenceMappingHandler) {
            window.evidenceMappingHandler.resetToNormalMode();
        }

        // Find and click the single mode button
        const singleButton = document.querySelector('[data-mode="single"]');
        if (singleButton) {
            singleButton.click();
        }
    }

    // Method to enable/disable modes
    setModeEnabled(mode, enabled) {
        const button = document.querySelector(`[data-mode="${mode}"]`);
        if (button) {
            if (enabled) {
                button.classList.remove('disabled');
                button.removeAttribute('disabled');
            } else {
                button.classList.add('disabled');
                button.setAttribute('disabled', 'disabled');
            }
        }
    }

    // Method to get current mode
    getCurrentMode() {
        return this.currentMode;
    }

    // Method to check if a mode is available
    isModeAvailable(mode) {
        const button = document.querySelector(`[data-mode="${mode}"]`);
        return button && !button.classList.contains('disabled') && !button.hasAttribute('disabled');
    }

    // Method to clear file selections
    clearFileSelections() {
        const groundTruthFile = document.getElementById('groundTruthFile');
        const audioFile = document.getElementById('audioFile');

        if (groundTruthFile) {
            groundTruthFile.value = '';
        }

        if (audioFile) {
            audioFile.value = '';
        }

        // Clear file status displays
        const fileStatuses = document.querySelectorAll('.file-status-item');
        fileStatuses.forEach(status => {
            status.remove();
        });

        // Reset upload zones
        const uploadZones = document.querySelectorAll('.upload-zone');
        uploadZones.forEach(zone => {
            zone.classList.remove('dragover');
        });
    }
}

// Initialize mode selector when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.modeSelector = new ModeSelector();
});
