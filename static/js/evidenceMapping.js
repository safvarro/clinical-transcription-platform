// Evidence Mapping Module - Simple HealthScribe Evidence Links

class EvidenceMappingHandler {
    constructor() {
        this.isEvidenceMode = false;
        this.transcriptionData = null;
        this.summaryData = null;
        this.healthScribeEvidenceMapping = null;
        this.initializeEventListeners();
    }

    initializeEventListeners() {
        // Search input - simple paste and highlight
        const searchInput = document.getElementById('evidenceSearchInput');
        if (searchInput) {
            // Prevent any form submission or page navigation
            searchInput.addEventListener('keydown', (e) => {
                if (e.key === 'Enter') {
                    e.preventDefault();
                    e.stopPropagation();
                    e.stopImmediatePropagation();
                    return false;
                }
            }, true); // Use capture phase to catch early

            searchInput.addEventListener('input', (e) => {
                // Don't prevent default on input - let typing work normally
                e.stopPropagation();
                // Ensure we're in evidence mode
                if (this.isEvidenceMode) {
                this.handleSearch(e.target.value);
                }
            }, true);

            // Also listen for paste events - don't prevent default, let paste happen first
            searchInput.addEventListener('paste', (e) => {
                // Don't prevent default - allow paste to complete
                e.stopPropagation();
                setTimeout(() => {
                    if (this.isEvidenceMode) {
                    this.handleSearch(e.target.value);
                    }
                }, 10);
            }, true);

            // Prevent any click events from bubbling
            searchInput.addEventListener('click', (e) => {
                e.stopPropagation();
            }, true);
        }

        // Clear search button
        const clearSearchBtn = document.getElementById('clearSearchBtn');
        if (clearSearchBtn) {
            clearSearchBtn.addEventListener('click', (e) => {
                e.preventDefault();
                e.stopPropagation();
                e.stopImmediatePropagation();
                this.clearSearch();
                return false;
            }, true);
        }
    }

    // Store HealthScribe evidence mapping data
    storeHealthScribeEvidenceMapping(evidenceMapping) {
        this.healthScribeEvidenceMapping = evidenceMapping;
        console.log('Stored HealthScribe evidence mapping:', evidenceMapping);
    }

    // Enter evidence mapping mode
    enterEvidenceMode() {
        this.isEvidenceMode = true;

        // Prevent any mode resets
        if (window.modeSelector) {
            // Don't allow mode changes while in evidence mapping
            window.modeSelector.currentMode = 'evidence';
        }

        // Show search bar
        const searchBar = document.getElementById('evidenceSearchBar');
        if (searchBar) {
            searchBar.style.display = 'block';
        }

        // Hide evidence results panel since we're highlighting directly
        const evidenceResults = document.getElementById('evidenceResults');
        if (evidenceResults) {
            evidenceResults.style.display = 'none';
        }

        // Ensure results section is visible
        const resultsSection = document.getElementById('results');
        if (resultsSection) {
            resultsSection.style.display = 'block';
        }

        // Ensure transcription is visible in right panel for highlighting
        if (this.transcriptionData && this.transcriptionData.transcript) {
            const rightPanelText = document.getElementById('rightPanelText');
            const rightPanelTitle = document.getElementById('rightPanelTitle');

            if (rightPanelText) {
                // Store current content if it's a summary
                if (!this.transcriptionData._evidenceModeSummary) {
                    this.transcriptionData._evidenceModeSummary = rightPanelText.innerHTML;
                }

                // Put transcription in right panel - use textContent to avoid HTML issues
                rightPanelText.textContent = this.transcriptionData.transcript;
            }

            if (rightPanelTitle) {
                rightPanelTitle.innerHTML = '<i class="fas fa-microphone"></i> Transcription';
            }

            // Put summary in left panel if available
            const summary = this.transcriptionData.generated_summary || this.transcriptionData.summary || '';
            if (summary) {
                const leftPanelText = document.getElementById('leftPanelText');
                const leftPanelTitle = document.getElementById('leftPanelTitle');

                if (leftPanelText && window.summaryHandler) {
                    const formattedSummary = window.summaryHandler.formatSoapNotes(summary);
                    leftPanelText.innerHTML = formattedSummary;
                }

                if (leftPanelTitle) {
                    leftPanelTitle.innerHTML = '<i class="fas fa-file-alt"></i> Summary';
                }
            }
        }

        // Update content header
        const contentTitle = document.querySelector('.content-title');
        if (contentTitle) {
            contentTitle.textContent = 'Evidence Mapping';
        }

        const contentSubtitle = document.querySelector('.content-subtitle');
        if (contentSubtitle) {
            contentSubtitle.textContent = 'Paste text from summary to highlight in transcription';
        }

        // Show back button
        const backButton = document.getElementById('backToUploadBtn');
        if (backButton) {
            backButton.style.display = 'block';
        }

        // Hide upload container to prevent accidental resets
        const uploadContainer = document.querySelector('.upload-container');
        if (uploadContainer) {
            uploadContainer.style.display = 'none';
        }

        // Disable the evidence mapping button
        this.disableEvidenceButton();

        console.log('Evidence mapping mode entered, transcription ready for highlighting');
    }

    // Simple search handler - just highlight text in transcription
    handleSearch(query) {
        // Ensure we're still in evidence mode
        if (!this.isEvidenceMode) {
            console.warn('Not in evidence mode, ignoring search');
            return;
        }

        if (!query || !query.trim()) {
            this.clearHighlights();
            return;
        }

        // Clear previous highlights
        this.clearHighlights();

        // Ensure transcription is in the right panel
        if (this.transcriptionData && this.transcriptionData.transcript) {
            const rightPanelText = document.getElementById('rightPanelText');
            if (rightPanelText && rightPanelText.textContent !== this.transcriptionData.transcript) {
                rightPanelText.textContent = this.transcriptionData.transcript;
            }
        }

        // If we have HealthScribe evidence mapping, use it
        if (this.healthScribeEvidenceMapping && this.healthScribeEvidenceMapping.evidence_mappings) {
            this.findAndHighlightEvidence(query.trim());
        } else {
            // Fallback to simple text search - use right panel for transcription
            const transcriptionPanel = document.getElementById('rightPanelText');

            if (transcriptionPanel && transcriptionPanel.textContent) {
                console.log('Highlighting text in transcription:', query.trim());
                this.highlightTextInElement(transcriptionPanel, query.trim());
            } else {
                console.warn('No transcription panel found for highlighting');
                // Try to restore transcription if missing
                if (this.transcriptionData && this.transcriptionData.transcript) {
                    const rightPanel = document.getElementById('rightPanelText');
                    if (rightPanel) {
                        rightPanel.textContent = this.transcriptionData.transcript;
                        this.highlightTextInElement(rightPanel, query.trim());
                    }
                }
            }
        }
    }

    // Find summary text and highlight corresponding transcription segments
    findAndHighlightEvidence(searchText) {
        const mappings = this.healthScribeEvidenceMapping.evidence_mappings;
        const searchTerm = searchText.toLowerCase().trim();

        // Find mappings where summary text contains the search term
        const matchingMappings = mappings.filter(mapping => {
            if (!mapping.summary_text) return false;
            const summaryText = mapping.summary_text.toLowerCase();
            return summaryText.includes(searchTerm);
        });

        if (matchingMappings.length === 0) {
            console.log('No matching summary text found for:', searchText);
            return;
        }

        console.log('Found matching mappings:', matchingMappings.length);

        // Highlight all matching transcript segments
        matchingMappings.forEach(mapping => {
            mapping.transcript_segments.forEach(segment => {
                if (segment.content) {
                    console.log('Highlighting transcript segment:', segment.content);
                    this.highlightTextInElement(
                        document.getElementById('rightPanelText'),
                        segment.content
                    );
                }
            });
        });
    }

    // Clear all highlights
    clearHighlights() {
        // Clear text highlights in transcription panel (right panel, not left)
        const transcriptionPanel = document.getElementById('rightPanelText');
        if (transcriptionPanel) {
            this.clearTextHighlights(transcriptionPanel);
        }
    }

    // Tokenize text into words (remove punctuation, lowercase)
    tokenize(text) {
        return text.toLowerCase()
            .replace(/[^\w\s]/g, ' ')
            .split(/\s+/)
            .filter(word => word.length > 0);
    }

    // Create word frequency vector
    createWordVector(tokens) {
        const vector = {};
        tokens.forEach(word => {
            vector[word] = (vector[word] || 0) + 1;
        });
        return vector;
    }

    // Calculate cosine similarity between two word vectors
    cosineSimilarity(vec1, vec2) {
        const words = new Set([...Object.keys(vec1), ...Object.keys(vec2)]);
        let dotProduct = 0;
        let norm1 = 0;
        let norm2 = 0;

        words.forEach(word => {
            const val1 = vec1[word] || 0;
            const val2 = vec2[word] || 0;
            dotProduct += val1 * val2;
            norm1 += val1 * val1;
            norm2 += val2 * val2;
        });

        if (norm1 === 0 || norm2 === 0) return 0;
        return dotProduct / (Math.sqrt(norm1) * Math.sqrt(norm2));
    }

    // Find best matching segment using cosine similarity
    findBestMatchWithCosineSimilarity(fullText, searchText) {
        const searchTokens = this.tokenize(searchText);
        const searchVector = this.createWordVector(searchTokens);

        if (searchTokens.length === 0) {
            console.log('Search text has no tokens after tokenization');
            return null;
        }

        // Use adaptive window size based on search text length (2-3x the search length, max 80 words)
        const adaptiveWindowSize = Math.min(Math.max(searchTokens.length * 2, 20), 80);
        console.log('Search tokens:', searchTokens.slice(0, 10).join(', '), '... (total:', searchTokens.length, ')');
        console.log('Using adaptive window size:', adaptiveWindowSize, 'words');

        // Remove speaker labels for matching but keep original for position mapping
        const textWithoutLabels = fullText.replace(/speaker\s+[a-z0-9]+:\s*/gi, ' ');
        const words = this.tokenize(textWithoutLabels);

        if (words.length === 0) {
            console.log('Transcription has no tokens after tokenization');
            return null;
        }

        let bestMatch = null;
        let bestSimilarity = 0;
        let bestWindowStart = 0;
        let bestWindowEnd = 0;

        // Slide window through the text with smaller, more precise windows
        for (let i = 0; i < words.length; i++) {
            const window = words.slice(i, Math.min(i + adaptiveWindowSize, words.length));
            const windowVector = this.createWordVector(window);
            const similarity = this.cosineSimilarity(searchVector, windowVector);

            if (similarity > bestSimilarity) {
                bestSimilarity = similarity;
                bestMatch = window.join(' ');
                bestWindowStart = i;
                bestWindowEnd = Math.min(i + window.length, words.length);
            }
        }

        console.log('Best similarity found:', bestSimilarity.toFixed(3));

        // Lower threshold to 0.15 (15% similarity) for better matching
        if (bestSimilarity >= 0.15 && bestMatch) {
            // Find the most relevant portion - focus on the core matching words
            // Find first and last significant words (not common stop words)
            const stopWords = new Set(['the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'is', 'are', 'was', 'were']);

            let firstSignificantWord = null;
            let lastSignificantWord = null;

            for (let i = bestWindowStart; i < bestWindowEnd; i++) {
                if (!stopWords.has(words[i]) && !firstSignificantWord) {
                    firstSignificantWord = words[i];
                }
                if (!stopWords.has(words[i])) {
                    lastSignificantWord = words[i];
                }
            }

            // Use first and last words if no significant words found
            const firstWord = firstSignificantWord || words[bestWindowStart];
            const lastWord = lastSignificantWord || words[bestWindowEnd - 1];

            let startIndex = 0;
            let endIndex = fullText.length;

            // Find first word position in original text (skip speaker labels)
            if (firstWord) {
                const firstWordPattern = new RegExp('\\b' + firstWord.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\b', 'i');
                let searchStart = 0;

                while (searchStart < fullText.length) {
                    const remaining = fullText.substring(searchStart);
                    const match = remaining.match(firstWordPattern);

                    if (match) {
                        const beforeMatch = fullText.substring(Math.max(0, searchStart + match.index - 30), searchStart + match.index);
                        if (!beforeMatch.match(/speaker\s+[a-z0-9]+:\s*$/i)) {
                            startIndex = searchStart + match.index;
                            break;
                        }
                        searchStart = searchStart + match.index + match[0].length;
                    } else {
                        break;
                    }
                }
            }

            // Find last word position - search forward from startIndex, limit search range
            if (lastWord && lastWord !== firstWord) {
                const lastWordPattern = new RegExp('\\b' + lastWord.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\b', 'i');
                // Search within a reasonable range from start (max 300 chars to keep it focused)
                const searchRange = Math.min(startIndex + 300, fullText.length);
                const searchText = fullText.substring(startIndex, searchRange);
                const match = searchText.match(lastWordPattern);

                if (match) {
                    endIndex = startIndex + match.index + match[0].length;
                } else {
                    // If not found in range, use a reasonable limit based on window size
                    endIndex = Math.min(startIndex + adaptiveWindowSize * 8, fullText.length);
                }
            } else if (firstWord) {
                // If same word, use a small extension
                endIndex = Math.min(startIndex + searchText.length * 2, fullText.length);
            }

            // Limit the highlight to a maximum reasonable length (200 chars max)
            const maxHighlightLength = 200;
            if (endIndex - startIndex > maxHighlightLength) {
                endIndex = startIndex + maxHighlightLength;
            }

            // Ensure we have valid positions
            if (startIndex >= endIndex) {
                endIndex = Math.min(startIndex + 100, fullText.length);
            }

            const matchedText = fullText.substring(startIndex, endIndex);

            console.log('Mapped positions - start:', startIndex, 'end:', endIndex, 'length:', endIndex - startIndex);
            console.log('Matched text:', matchedText.substring(0, 100) + '...');

            return {
                startIndex: startIndex,
                endIndex: endIndex,
                similarity: bestSimilarity,
                matchedText: matchedText
            };
        }

        console.log('Similarity too low:', bestSimilarity.toFixed(3), '(threshold: 0.15)');
        return null;
    }

    // Highlight text within an element using cosine similarity
    highlightTextInElement(element, searchText) {
        if (!element || !searchText) {
            console.log('Missing element or searchText:', { element: !!element, searchText });
            return;
        }

        console.log('Attempting to highlight using cosine similarity:', searchText);

        // Get full text content
        const fullText = element.textContent || element.innerText || '';

        if (!fullText || fullText.trim().length === 0) {
            console.log('Empty transcription text');
            return;
        }

        // First try exact match (faster)
        const searchLower = searchText.toLowerCase().trim();
        const fullTextLower = fullText.toLowerCase();
        let matchIndex = fullTextLower.indexOf(searchLower);

        // If exact match found, use it
        if (matchIndex !== -1) {
            const beforeMatch = fullText.substring(0, matchIndex);
            const actualMatch = fullText.substring(matchIndex, matchIndex + searchText.length);
            const afterMatch = fullText.substring(matchIndex + searchText.length);

            element.innerHTML = this.escapeHtml(beforeMatch) +
                              '<mark class="transcript-highlight">' + this.escapeHtml(actualMatch) + '</mark>' +
                              this.escapeHtml(afterMatch);
            console.log(`Exact match found and highlighted`);
            return;
        }

        // Try regex match with speaker labels
        const escapedSearch = searchText.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const pattern = new RegExp(`(?:speaker\\s+[a-z0-9]+:\\s*)?${escapedSearch.replace(/\s+/g, '\\s+')}`, 'i');
        const regexMatch = fullText.match(pattern);

        if (regexMatch) {
            matchIndex = regexMatch.index;
            const labelMatch = regexMatch[0].match(/^speaker\s+[a-z0-9]+:\s*/i);
            if (labelMatch) {
                matchIndex = matchIndex + labelMatch[0].length;
            }

            const beforeMatch = fullText.substring(0, matchIndex);
            const actualMatch = fullText.substring(matchIndex, matchIndex + searchText.length);
            const afterMatch = fullText.substring(matchIndex + searchText.length);

            element.innerHTML = this.escapeHtml(beforeMatch) +
                              '<mark class="transcript-highlight">' + this.escapeHtml(actualMatch) + '</mark>' +
                              this.escapeHtml(afterMatch);
            console.log(`Regex match found (with speaker label) and highlighted`);
            return;
        }

        // Use cosine similarity for semantic matching
        console.log('No exact match found, using cosine similarity...');
        const bestMatch = this.findBestMatchWithCosineSimilarity(fullText, searchText);

        if (bestMatch && bestMatch.similarity >= 0.15) {
            const beforeMatch = fullText.substring(0, bestMatch.startIndex);
            const matchedText = bestMatch.matchedText;
            const afterMatch = fullText.substring(bestMatch.endIndex);

            element.innerHTML = this.escapeHtml(beforeMatch) +
                              '<mark class="transcript-highlight" title="Similarity: ' + (bestMatch.similarity * 100).toFixed(1) + '%">' +
                              this.escapeHtml(matchedText) + '</mark>' +
                              this.escapeHtml(afterMatch);

            console.log(`✅ Cosine similarity match found: ${(bestMatch.similarity * 100).toFixed(1)}% similarity`);
            console.log(`Matched text: "${matchedText.substring(0, 150)}..."`);
        } else {
            console.log('❌ No match found (similarity too low or no match)');
            if (bestMatch) {
                console.log(`   Best similarity was: ${(bestMatch.similarity * 100).toFixed(1)}% (threshold: 15%)`);
            }
        }
    }

    // Escape HTML to prevent XSS
    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    // Clear text highlights in an element
    clearTextHighlights(element) {
        if (!element) return;

        const highlights = element.querySelectorAll('mark.transcript-highlight');
        highlights.forEach(highlight => {
            const parent = highlight.parentNode;
            parent.replaceChild(document.createTextNode(highlight.textContent), highlight);
            parent.normalize(); // Merge adjacent text nodes
        });
    }

    clearSearch() {
        const searchInput = document.getElementById('evidenceSearchInput');
        if (searchInput) {
            searchInput.value = '';
        }
        this.clearHighlights();
    }

    // Store evidence data
    storeEvidenceData(transcriptionData, summaryData) {
        this.transcriptionData = transcriptionData;
        this.summaryData = summaryData;
        console.log('Stored evidence data:', { transcriptionData, summaryData });
    }

    // Enable evidence button
    enableEvidenceButton() {
        const evidenceButton = document.querySelector('.evidence-button');
        if (evidenceButton) {
            evidenceButton.disabled = false;
            evidenceButton.classList.remove('disabled');
        }
    }

    // Disable evidence button
    disableEvidenceButton() {
        const evidenceButton = document.querySelector('.evidence-button');
        if (evidenceButton) {
            evidenceButton.disabled = true;
            evidenceButton.classList.add('disabled');
        }
    }

    resetToNormalMode() {
        // Only reset if explicitly called, not during search
        if (this.isEvidenceMode && document.getElementById('evidenceSearchInput')?.value) {
            console.log('Preventing reset during active search');
            return;
        }

        this.isEvidenceMode = false;

        // Hide search bar
        const searchBar = document.getElementById('evidenceSearchBar');
        if (searchBar) {
            searchBar.style.display = 'none';
        }

        // Hide evidence results
        const evidenceResults = document.getElementById('evidenceResults');
        if (evidenceResults) {
            evidenceResults.style.display = 'none';
        }

        this.clearSearch();

        // Reset content header
        const contentTitle = document.querySelector('.content-title');
        if (contentTitle) {
            contentTitle.textContent = 'Transcription Results';
        }

        const contentSubtitle = document.querySelector('.content-subtitle');
        if (contentSubtitle) {
            contentSubtitle.textContent = 'Review transcription and generated summary';
        }

        // Hide back button
        const backButton = document.getElementById('backToUploadBtn');
        if (backButton) {
            backButton.style.display = 'none';
        }

        // Show upload container again
        const uploadContainer = document.querySelector('.upload-container');
        if (uploadContainer) {
            uploadContainer.style.display = 'block';
        }
    }
}

const evidenceMappingHandler = new EvidenceMappingHandler();
