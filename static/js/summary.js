// Summary generation module

class SummaryHandler {
    constructor() {
        this.isSummaryMode = false;
        this.transcriptionData = null;
        this.initializeEventListeners();
    }

    initializeEventListeners() {
        // Generate Summary button
        const generateSummaryBtn = document.getElementById('generateSummaryBtn');
        if (generateSummaryBtn) {
            generateSummaryBtn.addEventListener('click', () => {
                this.handleGenerateSummary();
            });
        }

        // Evidence Mapping button
        const evidenceMappingBtn = document.getElementById('evidenceMappingBtn');
        if (evidenceMappingBtn) {
            evidenceMappingBtn.addEventListener('click', () => {
                this.handleEvidenceMapping();
            });
        }

        // Back to Upload button
        const backToUploadBtn = document.getElementById('backToUploadBtn');
        if (backToUploadBtn) {
            backToUploadBtn.addEventListener('click', () => {
                this.resetToNormalMode();
            });
        }
    }

    async handleGenerateSummary() {
        if (!this.transcriptionData || !this.transcriptionData.transcript) {
            alert('No transcription available. Please generate a transcription first.');
            return;
        }

        // Get selected summary model
        const summaryModelSelect = document.getElementById('summaryModelSelect');
        const selectedModel = summaryModelSelect ? summaryModelSelect.value : 'Nova Pro';

        if (!selectedModel) {
            alert('Please select a summary generation model.');
            return;
        }

        // Disable button and show loading
        const generateSummaryBtn = document.getElementById('generateSummaryBtn');
        if (generateSummaryBtn) {
            generateSummaryBtn.disabled = true;
            generateSummaryBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Generating...';
        }

        try {
            const response = await fetch('/generate_summary', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    transcription: this.transcriptionData.transcript,
                    model: selectedModel
                })
            });

            const data = await response.json();

            if (!data.success) {
                throw new Error(data.error || 'Failed to generate summary');
            }

            // Store the generated summary
            this.transcriptionData.generated_summary = data.summary;
            this.transcriptionData.summary_model = data.model_used;
            // Also store as summary for compatibility
            this.transcriptionData.summary = data.summary;

            // Display the summary
            this.displayGeneratedSummary(data.summary, data.model_used);

            // Enable evidence mapping button and update evidence mapping handler
            this.enableEvidenceButton();
            if (window.evidenceMappingHandler) {
                // Store the updated data in evidence mapping handler
                window.evidenceMappingHandler.storeEvidenceData(
                    this.transcriptionData,
                    data.summary
                );
            }

        } catch (error) {
            console.error('Summary generation error:', error);
            alert('Failed to generate summary: ' + error.message);
        } finally {
            // Re-enable button
            if (generateSummaryBtn) {
                generateSummaryBtn.disabled = false;
                generateSummaryBtn.innerHTML = '<i class="fas fa-file-alt"></i> Generate Summary';
            }
        }
    }

    displayGeneratedSummary(summary, modelUsed) {
        const rightPanelText = document.getElementById('rightPanelText');
        const rightPanelTitle = document.getElementById('rightPanelTitle');

        if (rightPanelText) {
            // Format the summary as SOAP notes
            const formattedSummary = this.formatSoapNotes(summary);
            rightPanelText.innerHTML = formattedSummary;
        }

        if (rightPanelTitle) {
            rightPanelTitle.innerHTML = `<i class="fas fa-file-alt"></i> Summary - <span id="selectedModelName">${modelUsed}</span>`;
        }

        // Show results section if not already visible
        showResults();
    }

    // Enable summary button when transcription is complete
    async enableSummaryButton() {
        const summaryBtn = document.getElementById('generateSummaryBtn');
        if (summaryBtn) {
            summaryBtn.disabled = false;
        }

        // Show summary generation section
        const summarySection = document.getElementById('summaryGenerationSection');
        if (summarySection) {
            summarySection.style.display = 'block';
        }

        // Load available models
        await this.loadAvailableModels();
    }

    async loadAvailableModels() {
        try {
            const response = await fetch('/get_available_summary_models');
            const data = await response.json();

            if (data.success && data.models) {
                const summaryModelSelect = document.getElementById('summaryModelSelect');
                if (summaryModelSelect) {
                    // Clear existing options except the first one
                    summaryModelSelect.innerHTML = '';

                    // Add available models
                    data.models.forEach(model => {
                        const option = document.createElement('option');
                        option.value = model;
                        option.textContent = model;
                        summaryModelSelect.appendChild(option);
                    });

                    // Set default to first available model
                    if (data.models.length > 0) {
                        summaryModelSelect.value = data.models[0];
                    }
                }
            }
        } catch (error) {
            console.error('Error loading available models:', error);
            // Use default models if API fails
            const summaryModelSelect = document.getElementById('summaryModelSelect');
            if (summaryModelSelect) {
                summaryModelSelect.innerHTML = `
                    <option value="Nova Pro">Nova Pro</option>
                    <option value="Titan Text Express">Titan Text Express</option>
                `;
            }
        }
    }

    // Disable summary button
    disableSummaryButton() {
        const summaryBtn = document.getElementById('generateSummaryBtn');
        if (summaryBtn) {
            summaryBtn.disabled = true;
        }

        // Hide summary generation section
        const summarySection = document.getElementById('summaryGenerationSection');
        if (summarySection) {
            summarySection.style.display = 'none';
        }
    }

    // Enable evidence mapping button when summary is generated
    enableEvidenceButton() {
        const evidenceBtn = document.getElementById('evidenceMappingBtn');
        if (evidenceBtn) {
            evidenceBtn.disabled = false;
            evidenceBtn.classList.remove('disabled');
        }
        // Also enable via evidence mapping handler
        if (window.evidenceMappingHandler) {
            window.evidenceMappingHandler.enableEvidenceButton();
        }
    }

    // Disable evidence mapping button
    disableEvidenceButton() {
        const evidenceBtn = document.getElementById('evidenceMappingBtn');
        if (evidenceBtn) {
            evidenceBtn.disabled = true;
        }
    }

    // Enter summary mode
    enterSummaryMode() {
        this.isSummaryMode = true;

        // Hide upload section
        const uploadContainer = document.querySelector('.upload-container');
        uploadContainer.style.display = 'none';

        // Hide mode selector
        const modeSelector = document.querySelector('.mode-selector');
        modeSelector.style.display = 'none';

        // Show back button
        const backButton = document.getElementById('backToUploadBtn');
        backButton.style.display = 'block';

        // Update content header
        const contentTitle = document.querySelector('.content-title');
        contentTitle.textContent = 'Summary Analysis';

        const contentSubtitle = document.querySelector('.content-subtitle');
        contentSubtitle.textContent = 'Review transcription and generated summary';

        // Update panel titles and content
        this.updatePanelContent();

        // Disable the summary button and enable evidence mapping
        this.disableSummaryButton();
        this.enableEvidenceButton();
        evidenceMappingHandler.enableEvidenceButton();

        // Show results section if not already visible
        showResults();
    }

    // Update panel content for summary mode
    updatePanelContent() {
        const leftPanelTitle = document.getElementById('leftPanelTitle');
        const rightPanelTitle = document.getElementById('rightPanelTitle');
        const leftPanelText = document.getElementById('leftPanelText');
        const rightPanelText = document.getElementById('rightPanelText');

        // Update titles with null checks
        if (leftPanelTitle) {
            leftPanelTitle.textContent = 'Transcription';
        }
        if (rightPanelTitle) {
            rightPanelTitle.textContent = 'Summary';
        }

        // Update icons with null checks
        if (leftPanelTitle) {
            const leftIcon = leftPanelTitle.parentElement.querySelector('i');
            if (leftIcon) {
                leftIcon.className = 'fas fa-microphone';
            }
        }
        if (rightPanelTitle) {
            const rightIcon = rightPanelTitle.parentElement.querySelector('i');
            if (rightIcon) {
                rightIcon.className = 'fas fa-file-alt';
            }
        }

        // Move transcription to left panel
        const transcriptionText = document.getElementById('transcriptionText');
        if (transcriptionText && transcriptionText.textContent && leftPanelText) {
            leftPanelText.textContent = transcriptionText.textContent;
        }

        // Extract and display summary from HealthScribe data
        this.displaySummary();
    }

    // Display the summary from HealthScribe data or generated summary
    displaySummary() {
        const rightPanelText = document.getElementById('rightPanelText');

        if (!rightPanelText) {
            console.warn('Right panel text element not found');
            return;
        }

        // Check if we have a generated summary (from Bedrock)
        if (this.transcriptionData && this.transcriptionData.generated_summary) {
            const formattedSummary = this.formatSoapNotes(this.transcriptionData.generated_summary);
            rightPanelText.innerHTML = formattedSummary;
            return;
        }

        // Check if we have HealthScribe data with summary
        if (this.transcriptionData && this.transcriptionData.summary) {
            // Format the summary as SOAP notes
            const formattedSummary = this.formatSoapNotes(this.transcriptionData.summary);
            rightPanelText.innerHTML = formattedSummary;
        } else {
            // Show message to generate summary
            rightPanelText.textContent = 'No summary available. Click "Generate Summary" to create one using AI models.';
        }
    }

    // Extract summary from transcription (placeholder implementation)
    extractSummaryFromTranscription(transcription) {
        // This is a placeholder - in a real implementation, you would:
        // 1. Parse the HealthScribe JSON response
        // 2. Extract the summary section
        // 3. Format it properly

        // For now, we'll show a simple extraction
        const lines = transcription.split('\n');
        const summaryLines = lines.filter(line =>
            line.toLowerCase().includes('summary') ||
            line.toLowerCase().includes('assessment') ||
            line.toLowerCase().includes('diagnosis') ||
            line.toLowerCase().includes('plan')
        );

        if (summaryLines.length > 0) {
            return summaryLines.join('\n\n');
        } else {
            return 'Summary extraction not available. Please use HealthScribe for automatic summary generation.';
        }
    }

    // Format SOAP notes from summary data
    formatSoapNotes(summaryText) {
        try {
            // Check if the summary already has markdown headers
            if (summaryText.includes('## ')) {
                return this.formatMarkdownAsSoap(summaryText);
            }

            // Try to parse as JSON first
            try {
                const jsonData = JSON.parse(summaryText);
                return this.formatJsonAsSoap(jsonData);
            } catch (e) {
                // Not JSON, treat as plain text
                return this.formatPlainTextAsSoap(summaryText);
            }
        } catch (error) {
            console.error('Error formatting SOAP notes:', error);
            return `<div class="soap-notes"><div class="soap-section summary"><h2>CLINICAL SUMMARY</h2><p>${summaryText}</p></div></div>`;
        }
    }

    formatMarkdownAsSoap(markdownText) {
        // Convert markdown headers to SOAP sections
        let html = '<div class="soap-notes">';

        const sections = markdownText.split('## ');
        sections.forEach((section, index) => {
            if (index === 0 && !section.trim()) return; // Skip empty first section

            const lines = section.split('\n');
            const header = lines[0].trim();
            const content = lines.slice(1).join('\n').trim();

            if (header && content) {
                const sectionClass = this.getSoapSectionClass(header);
                html += `<div class="soap-section ${sectionClass}">`;
                html += `<h2 data-section="${header.toUpperCase()}">${header}</h2>`;
                html += `<div class="medical-content">${this.formatContent(content)}</div>`;
                html += '</div>';
            }
        });

        html += '</div>';
        return html;
    }

    formatJsonAsSoap(jsonData) {
        let html = '<div class="soap-notes">';

        // Handle different JSON structures
        if (jsonData.ClinicalDocumentation) {
            jsonData.ClinicalDocumentation.forEach(doc => {
                const sectionClass = this.getSoapSectionClass(doc.Type);
                const sectionName = doc.Type.replace('_', ' ').toUpperCase();
                html += `<div class="soap-section ${sectionClass}">`;
                html += `<h2 data-section="${sectionName}">${sectionName}</h2>`;
                html += `<div class="medical-content">${this.formatContent(doc.Content)}</div>`;
                html += '</div>';
            });
        } else if (jsonData.MedicalScribeOutput) {
            Object.entries(jsonData.MedicalScribeOutput).forEach(([key, value]) => {
                if (typeof value === 'string' && value.trim()) {
                    const sectionClass = this.getSoapSectionClass(key);
                    const sectionName = key.replace('_', ' ').toUpperCase();
                    html += `<div class="soap-section ${sectionClass}">`;
                    html += `<h2 data-section="${sectionName}">${sectionName}</h2>`;
                    html += `<div class="medical-content">${this.formatContent(value)}</div>`;
                    html += '</div>';
                }
            });
        } else {
            // Generic JSON handling
            Object.entries(jsonData).forEach(([key, value]) => {
                if (typeof value === 'string' && value.trim()) {
                    const sectionClass = this.getSoapSectionClass(key);
                    const sectionName = key.replace('_', ' ').toUpperCase();
                    html += `<div class="soap-section ${sectionClass}">`;
                    html += `<h2 data-section="${sectionName}">${sectionName}</h2>`;
                    html += `<div class="medical-content">${this.formatContent(value)}</div>`;
                    html += '</div>';
                }
            });
        }

        html += '</div>';
        return html;
    }

    formatPlainTextAsSoap(plainText) {
        // Check if this is raw JSON data
        if (plainText.includes('Raw HealthScribe Summary Data:')) {
            return this.formatRawJsonAsSoap(plainText);
        }

        // Try to identify sections in plain text
        const sections = this.parsePlainTextSections(plainText);

        let html = '<div class="soap-notes">';
        sections.forEach(section => {
            const sectionClass = this.getSoapSectionClass(section.title);
            const sectionName = section.title.toUpperCase();
            html += `<div class="soap-section ${sectionClass}">`;
            html += `<h2 data-section="${sectionName}">${sectionName}</h2>`;
            html += `<div class="medical-content">${this.formatContent(section.content)}</div>`;
            html += '</div>';
        });
        html += '</div>';

        return html;
    }

    formatRawJsonAsSoap(rawText) {
        try {
            // Extract the JSON part
            const jsonStart = rawText.indexOf('{');
            if (jsonStart === -1) {
                return `<div class="soap-notes"><div class="soap-section summary"><h2>CLINICAL SUMMARY</h2><p>${rawText}</p></div></div>`;
            }

            const jsonText = rawText.substring(jsonStart);
            const jsonData = JSON.parse(jsonText);

            let html = '<div class="soap-notes">';
            html += '<div class="soap-section summary">';
            html += '<h2>HEALTHSCRIBE SUMMARY DATA</h2>';

            // Format the JSON data in a readable way
            Object.entries(jsonData).forEach(([key, value]) => {
                if (value && typeof value === 'object') {
                    html += `<h3>${key.replace(/_/g, ' ').toUpperCase()}</h3>`;
                    html += `<div class="medical-content"><pre>${JSON.stringify(value, null, 2)}</pre></div>`;
                } else if (value && typeof value === 'string' && value.trim()) {
                    html += `<h3>${key.replace(/_/g, ' ').toUpperCase()}</h3>`;
                    html += `<div class="medical-content">${this.formatContent(value)}</div>`;
                }
            });

            html += '</div></div>';
            return html;

        } catch (error) {
            console.error('Error formatting raw JSON:', error);
            return `<div class="soap-notes"><div class="soap-section summary"><h2>CLINICAL SUMMARY</h2><p>${rawText}</p></div></div>`;
        }
    }

    parsePlainTextSections(text) {
        const sections = [];
        const lines = text.split('\n');
        let currentSection = { title: 'CLINICAL SUMMARY', content: [] };

        const sectionPatterns = {
            'SUBJECTIVE': /^(subjective|s:)/i,
            'OBJECTIVE': /^(objective|o:)/i,
            'ASSESSMENT': /^(assessment|a:)/i,
            'PLAN': /^(plan|p:)/i,
            'CHIEF COMPLAINT': /^(chief complaint|cc:)/i,
            'HISTORY': /^(history|hpi:)/i,
            'PHYSICAL EXAM': /^(physical exam|pe:)/i,
            'DIAGNOSIS': /^(diagnosis|dx:)/i,
            'TREATMENT': /^(treatment|tx:)/i
        };

        lines.forEach(line => {
            let isNewSection = false;
            let sectionTitle = '';

            for (const [title, pattern] of Object.entries(sectionPatterns)) {
                if (pattern.test(line.trim())) {
                    isNewSection = true;
                    sectionTitle = title;
                    break;
                }
            }

            if (isNewSection) {
                if (currentSection.content.length > 0) {
                    sections.push(currentSection);
                }
                currentSection = { title: sectionTitle, content: [line.trim()] };
            } else if (line.trim()) {
                currentSection.content.push(line);
            }
        });

        if (currentSection.content.length > 0) {
            sections.push(currentSection);
        }

        return sections.length > 0 ? sections : [{ title: 'CLINICAL SUMMARY', content: [text] }];
    }

    getSoapSectionClass(sectionName) {
        const name = sectionName.toLowerCase();
        if (name.includes('subjective')) return 'subjective';
        if (name.includes('objective')) return 'objective';
        if (name.includes('assessment')) return 'assessment';
        if (name.includes('plan')) return 'plan';
        if (name.includes('summary')) return 'summary';
        return 'summary'; // default
    }

    formatContent(content) {
        // Convert plain text to HTML with proper formatting
        if (Array.isArray(content)) {
            content = content.join('\n');
        }

        // Clean up the content first
        content = content.trim();

        // Convert double line breaks to paragraph breaks
        let formatted = content
            .replace(/\n\n+/g, '</p><p>')
            .replace(/\n/g, '<br>')
            .replace(/^/, '<p>')
            .replace(/$/, '</p>')
            .replace(/<p><\/p>/g, '');

        // Add some spacing for better readability
        formatted = formatted.replace(/\. /g, '. ');

        return formatted;
    }

    // Handle evidence mapping functionality
    handleEvidenceMapping() {
        console.log('Evidence mapping functionality triggered');

        // Store data for evidence mapping
        if (this.transcriptionData) {
            // Get summary from either HealthScribe or AI-generated
            const summary = this.transcriptionData.generated_summary || this.transcriptionData.summary || '';

            // Store evidence data with both transcription and summary
            evidenceMappingHandler.storeEvidenceData(this.transcriptionData, summary);

            // Pass HealthScribe evidence mapping if available
            if (this.transcriptionData.evidence_mapping) {
                evidenceMappingHandler.storeHealthScribeEvidenceMapping(this.transcriptionData.evidence_mapping);
            }

            // Enter evidence mode - this will set up the view properly
            evidenceMappingHandler.enterEvidenceMode();
        } else {
            alert('No transcription data available. Please generate a transcription first.');
        }
    }

    // Prepare the view for evidence mapping - ensure transcription is visible
    prepareEvidenceMappingView() {
        const leftPanelText = document.getElementById('leftPanelText');
        const rightPanelText = document.getElementById('rightPanelText');
        const leftPanelTitle = document.getElementById('leftPanelTitle');
        const rightPanelTitle = document.getElementById('rightPanelTitle');

        // Store current summary in a temporary element if needed
        if (this.transcriptionData && (this.transcriptionData.generated_summary || this.transcriptionData.summary)) {
            // Store summary for later display
            if (!this.transcriptionData._storedSummary) {
                this.transcriptionData._storedSummary = rightPanelText ? rightPanelText.innerHTML : '';
            }
        }

        // Make sure transcription is in the right panel for highlighting
        if (this.transcriptionData && this.transcriptionData.transcript && rightPanelText) {
            // Store the current content (summary) before switching
            if (!this.transcriptionData._summaryContent) {
                this.transcriptionData._summaryContent = rightPanelText.innerHTML;
            }

            // Put transcription in right panel for highlighting
            rightPanelText.textContent = this.transcriptionData.transcript;

            // Update title
            if (rightPanelTitle) {
                rightPanelTitle.innerHTML = '<i class="fas fa-microphone"></i> Transcription (for highlighting)';
            }
        }

        // Put summary in left panel if available
        if (this.transcriptionData) {
            const summary = this.transcriptionData.generated_summary || this.transcriptionData.summary || '';
            if (summary && leftPanelText) {
                const formattedSummary = this.formatSoapNotes(summary);
                leftPanelText.innerHTML = formattedSummary;

                if (leftPanelTitle) {
                    leftPanelTitle.innerHTML = '<i class="fas fa-file-alt"></i> Summary';
                }
            }
        }
    }

    // Store transcription data for summary mode
    storeTranscriptionData(data) {
        this.transcriptionData = data;
    }

    // Reset to normal mode
    resetToNormalMode() {
        this.isSummaryMode = false;

        // Show upload section
        const uploadContainer = document.querySelector('.upload-container');
        uploadContainer.style.display = 'block';

        // Show mode selector
        const modeSelector = document.querySelector('.mode-selector');
        modeSelector.style.display = 'flex';

        // Hide back button
        const backButton = document.getElementById('backToUploadBtn');
        backButton.style.display = 'none';

        // Disable both action buttons
        this.disableSummaryButton();
        this.disableEvidenceButton();
        evidenceMappingHandler.disableEvidenceButton();
        evidenceMappingHandler.resetToNormalMode();

        // Reset content header
        const contentTitle = document.querySelector('.content-title');
        contentTitle.textContent = 'Transcription Evaluation and Analysis';

        const contentSubtitle = document.querySelector('.content-subtitle');
        contentSubtitle.textContent = 'Upload your audio file and ground truth text to evaluate transcription accuracy';

        // Reset panel titles and content
        this.resetPanelContent();

        // Hide the summary button
        this.hideSummaryButton();
    }

    // Reset panel content to normal mode
    resetPanelContent() {
        const leftPanelTitle = document.getElementById('leftPanelTitle');
        const rightPanelTitle = document.getElementById('rightPanelTitle');
        const leftPanelText = document.getElementById('leftPanelText');
        const rightPanelText = document.getElementById('rightPanelText');

        // Reset titles with null checks
        if (leftPanelTitle) {
            leftPanelTitle.textContent = 'Ground Truth';
        }
        if (rightPanelTitle) {
            const selectedModelName = document.getElementById('selectedModelName');
            const modelName = selectedModelName ? selectedModelName.textContent : '';
            rightPanelTitle.textContent = 'Transcription - ' + modelName;
        }

        // Reset icons with null checks
        if (leftPanelTitle) {
            const leftIcon = leftPanelTitle.parentElement.querySelector('i');
            if (leftIcon) {
                leftIcon.className = 'fas fa-file-text';
            }
        }
        if (rightPanelTitle) {
            const rightIcon = rightPanelTitle.parentElement.querySelector('i');
            if (rightIcon) {
                rightIcon.className = 'fas fa-microphone';
            }
        }

        // Reset content with null checks
        const groundTruthText = document.getElementById('groundTruthText');
        const transcriptionText = document.getElementById('transcriptionText');

        if (groundTruthText && leftPanelText) {
            leftPanelText.textContent = groundTruthText.textContent;
        }

        if (transcriptionText && rightPanelText) {
            rightPanelText.textContent = transcriptionText.textContent;
        }
    }
}

// Initialize summary handler when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.summaryHandler = new SummaryHandler();
});
