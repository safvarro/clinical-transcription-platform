#!/usr/bin/env python3
"""
Setup script to download NLTK data for deployment
"""
import os
import nltk
import ssl

try:
    _create_unverified_https_context = ssl._create_unverified_context
except AttributeError:
    pass
else:
    ssl._create_default_https_context = _create_unverified_https_context

def setup_nltk_data():
    """Download required NLTK data to local directory"""
    # Create nltk_data directory
    nltk_data_path = os.path.join(os.path.dirname(__file__), 'nltk_data')
    os.makedirs(nltk_data_path, exist_ok=True)
    
    # Add the local path to NLTK data path
    nltk.data.path.append(nltk_data_path)
    
    # Download required NLTK data
    print("Downloading NLTK data...")
    
    try:
        # Download punkt tokenizer
        nltk.download('punkt', download_dir=nltk_data_path, quiet=True)
        print("✓ Downloaded punkt tokenizer")
        
        # Download wordnet for lemmatization
        nltk.download('wordnet', download_dir=nltk_data_path, quiet=True)
        print("✓ Downloaded wordnet")
        
        # Download averaged_perceptron_tagger for better lemmatization
        nltk.download('averaged_perceptron_tagger', download_dir=nltk_data_path, quiet=True)
        print("✓ Downloaded averaged_perceptron_tagger")
        
        print(f"\nNLTK data downloaded successfully to: {nltk_data_path}")
        
    except Exception as e:
        print(f"Error downloading NLTK data: {e}")
        return False
    
    return True

if __name__ == "__main__":
    setup_nltk_data() 