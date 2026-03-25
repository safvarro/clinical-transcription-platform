// Utility functions for the transcription analysis platform

// Show loading overlay
function showLoading() {
    document.getElementById('loading').style.display = 'block';
}

// Hide loading overlay
function hideLoading() {
    document.getElementById('loading').style.display = 'none';
}

// Show results section
function showResults() {
    document.getElementById('results').style.display = 'block';
}

// Hide results section
function hideResults() {
    document.getElementById('results').style.display = 'none';
}

// Show accuracy metrics
function showAccuracyMetrics() {
    document.getElementById('accuracyDisplay').style.display = 'block';
}

// Hide accuracy metrics
function hideAccuracyMetrics() {
    document.getElementById('accuracyDisplay').style.display = 'none';
}

// Format file size
function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

// Validate file type
function validateFileType(file, allowedTypes) {
    const fileExtension = file.name.split('.').pop().toLowerCase();
    return allowedTypes.includes('.' + fileExtension);
}

// Create file status element
function createFileStatus(fileName, success = true) {
    const icon = success ? 'fas fa-check' : 'fas fa-times';
    const className = success ? 'file-status-item' : 'file-status-item error';
    return `<div class="${className}"><i class="${icon}"></i>${fileName} ${success ? 'loaded successfully' : 'failed to load'}</div>`;
}

// Handle API errors
function handleApiError(error) {
    console.error('API Error:', error);
    hideLoading();
    alert('Error: ' + (error.message || 'An unexpected error occurred'));
}

// Debounce function for performance
function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
} 