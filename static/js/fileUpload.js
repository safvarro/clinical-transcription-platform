// File upload handling module

class FileUploadHandler {
    constructor() {
        this.initializeEventListeners();
    }

    initializeEventListeners() {
        // Ground truth file handling
        document.getElementById('groundTruthFile').addEventListener('change', (e) => {
            this.handleGroundTruthFile(e.target.files[0]);
        });

        // Audio file handling
        document.getElementById('audioFile').addEventListener('change', (e) => {
            this.handleAudioFile(e.target.files[0]);
        });

        // Setup drag and drop
        this.setupDragAndDrop('groundTruthFile', 'groundTruthPreview');
        this.setupDragAndDrop('audioFile', 'audioPreview');
    }

    handleGroundTruthFile(file) {
        if (!file) return;

        const fileName = file.name.toLowerCase();
        let content = '';
        
        if (fileName.endsWith('.txt') || fileName.endsWith('.md')) {
            const reader = new FileReader();
            reader.onload = (e) => {
                content = e.target.result;
                const groundTruthPreview = document.getElementById('groundTruthPreview');
                const groundTruthText = document.getElementById('groundTruthText');
                
                if (groundTruthPreview) {
                    groundTruthPreview.innerHTML = createFileStatus(file.name);
                }
                if (groundTruthText) {
                    groundTruthText.textContent = content;
                }
                // Show the results section to display the ground truth
                showResults();
            };
            reader.readAsText(file);
        } else if (fileName.endsWith('.pdf') || fileName.endsWith('.docx')) {
            // For PDF and DOCX files, we'll show a message that the content will be extracted on the server
            const groundTruthPreview = document.getElementById('groundTruthPreview');
            const groundTruthText = document.getElementById('groundTruthText');
            
            if (groundTruthPreview) {
                groundTruthPreview.innerHTML = createFileStatus(file.name) + ' (content will be extracted on server)';
            }
            if (groundTruthText) {
                groundTruthText.textContent = 'Content will be extracted from ' + file.name + ' during processing...';
            }
            // Show the results section
            showResults();
        }
    }

    handleAudioFile(file) {
        if (!file) return;

        const audioUrl = URL.createObjectURL(file);
        const audioPreview = document.getElementById('audioPreview');
        
        if (audioPreview) {
            audioPreview.innerHTML = `
                ${createFileStatus(file.name)}
                <audio controls class="audio-player">
                    <source src="${audioUrl}" type="audio/${file.name.split('.').pop()}">
                </audio>
            `;
        }
    }

    setupDragAndDrop(inputId, previewId) {
        const input = document.getElementById(inputId);
        const preview = document.getElementById(previewId);
        
        if (!input || !preview) {
            console.warn(`Drag and drop setup failed: ${inputId} or ${previewId} not found`);
            return;
        }
        
        input.addEventListener('dragover', (e) => {
            e.preventDefault();
            preview.classList.add('dragover');
        });
        
        input.addEventListener('dragleave', (e) => {
            e.preventDefault();
            preview.classList.remove('dragover');
        });
        
        input.addEventListener('drop', (e) => {
            e.preventDefault();
            preview.classList.remove('dragover');
            const files = e.dataTransfer.files;
            if (files.length > 0) {
                input.files = files;
                input.dispatchEvent(new Event('change'));
            }
        });
    }

    validateFiles() {
        const audioFile = document.getElementById('audioFile').files[0];
        const groundTruthFile = document.getElementById('groundTruthFile').files[0];
        
        console.log('Validating files:', {
            audioFile: audioFile ? audioFile.name : 'null',
            groundTruthFile: groundTruthFile ? groundTruthFile.name : 'null'
        });
        
        if (!audioFile || !groundTruthFile) {
            alert('Please select both audio and ground truth files.');
            return false;
        }

        // Check file size (25MB limit)
        if (audioFile.size > 25 * 1024 * 1024) {
            alert('Audio file is too large. Maximum size is 25MB.');
            return false;
        }

        console.log('Files validated successfully');
        return true;
    }

    getFormData() {
        const formData = new FormData();
        const audioFile = document.getElementById('audioFile').files[0];
        const groundTruthFile = document.getElementById('groundTruthFile').files[0];
        const selectedModel = document.getElementById('modelSelect').value;
        
        console.log('Creating form data:', {
            audioFile: audioFile ? audioFile.name : 'null',
            groundTruthFile: groundTruthFile ? groundTruthFile.name : 'null',
            selectedModel: selectedModel
        });
        
        formData.append('audio_file', audioFile);
        formData.append('ground_truth_file', groundTruthFile);
        formData.append('model', selectedModel);
        
        return formData;
    }
}

// Initialize file upload handler when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.fileUploadHandler = new FileUploadHandler();
}); 