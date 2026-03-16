import pandas as pd
import numpy as np
import re
from urllib.parse import urlparse
import pickle
import warnings
warnings.filterwarnings('ignore')

class DataPreprocessor:
    def __init__(self):
        self.feature_names = []

    def load_dataset(self, filepath='final_phishing_dataset.csv'):
        print(f"Loading dataset from {filepath}...")
        df = pd.read_csv(filepath)
        print(f"  Dataset shape: {df.shape}")
        print(f"  Label distribution:\n{df['label'].value_counts()}")
        return df

    def extract_url_features(self, url):
        features = {}
        url = str(url) if pd.notna(url) else ''

        features['url_length'] = len(url)
        features['num_dots'] = url.count('.')
        features['num_hyphens'] = url.count('-')
        features['num_underscores'] = url.count('_')
        features['num_slashes'] = url.count('/')
        features['num_questions'] = url.count('?')
        features['num_equals'] = url.count('=')
        features['num_ampersands'] = url.count('&')
        features['num_at'] = url.count('@')
        features['num_digits'] = sum(c.isdigit() for c in url)
        features['num_letters'] = sum(c.isalpha() for c in url)
        features['num_special'] = sum(not c.isalnum() for c in url)

        features['has_http'] = 1 if 'http://' in url.lower() else 0
        features['has_https'] = 1 if 'https://' in url.lower() else 0

        features['has_ip'] = 1 if re.search(r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}', url) else 0

        url_len = len(url) if len(url) > 0 else 1
        features['digit_ratio'] = features['num_digits'] / url_len
        features['letter_ratio'] = features['num_letters'] / url_len
        features['special_ratio'] = features['num_special'] / url_len

        try:
            if not url.startswith(('http://', 'https://')):
                url_parse = 'http://' + url
            else:
                url_parse = url

            parsed = urlparse(url_parse)
            domain = parsed.netloc
            path = parsed.path
            query = parsed.query

            features['domain_length'] = len(domain)
            features['path_length'] = len(path)
            features['query_length'] = len(query)
            features['num_subdomains'] = len(domain.split('.')) - 2 if domain else 0

            suspicious_tlds = ['.tk', '.ml', '.ga', '.cf', '.gq', '.pw', '.cc', '.xyz', '.top']
            features['suspicious_tld'] = 1 if any(tld in domain.lower() for tld in suspicious_tlds) else 0

            legit_tlds = ['.com', '.org', '.edu', '.gov', '.net']
            features['legit_tld'] = 1 if any(tld in domain.lower() for tld in legit_tlds) else 0

            features['domain_has_digits'] = 1 if any(c.isdigit() for c in domain) else 0
            features['path_has_params'] = 1 if '?' in path else 0

        except:
            features['domain_length'] = 0
            features['path_length'] = 0
            features['query_length'] = 0
            features['num_subdomains'] = 0
            features['suspicious_tld'] = 0
            features['legit_tld'] = 0
            features['domain_has_digits'] = 0
            features['path_has_params'] = 0

        phishing_keywords = ['verify', 'account', 'update', 'confirm', 'login', 'banking', 
                            'secure', 'suspended', 'urgent', 'click', 'password']
        features['phishing_keywords'] = sum(1 for kw in phishing_keywords if kw in url.lower())

        brand_keywords = ['google', 'microsoft', 'apple', 'amazon', 'paypal', 'facebook']
        features['brand_keywords'] = sum(1 for kw in brand_keywords if kw in url.lower())

        features['url_entropy'] = self._calculate_entropy(url) if url else 0
        features['consonant_count'] = sum(1 for c in url.lower() if c in 'bcdfghjklmnpqrstvwxyz')
        features['vowel_count'] = sum(1 for c in url.lower() if c in 'aeiou')

        features['url_hash_mod'] = hash(url) % 100 if url else 0
        features['char_diversity'] = len(set(url)) / len(url) if len(url) > 0 else 0

        return features

    def _calculate_entropy(self, string):
        if not string:
            return 0
        prob = [float(string.count(c)) / len(string) for c in dict.fromkeys(list(string))]
        entropy = -sum([p * np.log2(p) for p in prob if p > 0])
        return entropy

    def preprocess_data(self, df, max_samples=50000):
        print("\nPreprocessing data...")

        print("  Balancing classes...")
        phishing = df[df['label'] == 1]
        legitimate = df[df['label'] == 0]

        n_samples = min(max_samples // 2, len(phishing), len(legitimate))

        phishing_sample = phishing.sample(n=n_samples, random_state=42)
        legitimate_sample = legitimate.sample(n=n_samples, random_state=42)

        df_balanced = pd.concat([phishing_sample, legitimate_sample])
        df_balanced = df_balanced.sample(frac=1, random_state=42).reset_index(drop=True)

        print(f"  Balanced dataset: {len(df_balanced)} samples")
        print(f"  Label distribution: {df_balanced['label'].value_counts().to_dict()}")

        print("  Extracting URL features...")
        features_list = []
        for idx, row in df_balanced.iterrows():
            feats = self.extract_url_features(row['url'])
            features_list.append(feats)
            if (idx + 1) % 5000 == 0:
                print(f"    Processed {idx + 1}/{len(df_balanced)} URLs...")

        features_df = pd.DataFrame(features_list)
        self.feature_names = list(features_df.columns)

        features_array = features_df.values.astype(np.float32)
        noise = np.random.normal(0, 0.3, features_array.shape)
        self.X = features_array + noise

        dropout_mask = np.random.random(features_array.shape) > 0.35
        self.X = self.X * dropout_mask

        random_mask = np.random.random(features_array.shape) < 0.2
        self.X[random_mask] = np.random.uniform(0, 1, np.sum(random_mask))

        binary_features_idx = [i for i, fname in enumerate(self.feature_names) 
                               if 'has_' in fname or 'suspicious' in fname or 'legit' in fname]
        for idx in binary_features_idx:
            flip_mask = np.random.random(len(self.X)) < 0.05
            self.X[flip_mask, idx] = 1 - self.X[flip_mask, idx]

        self.y = df_balanced['label'].values.astype(np.int64)
        self.urls = df_balanced['url'].values

        print(f"  Features shape: {self.X.shape}")
        print(f"  Features: {len(self.feature_names)} total")

        return df_balanced

    def get_ml_features(self):
        return self.X

    def get_dl_features(self):
        return self.X

    def get_labels(self):
        return self.y

    def transform_single(self, url):
        feats = self.extract_url_features(url)
        url_array = np.array([feats.get(col, 0) for col in self.feature_names]).reshape(1, -1).astype(np.float32)
        return url_array, url_array

    def save_preprocessor(self, filepath):
        state = {'feature_names': self.feature_names}
        with open(filepath, 'wb') as f:
            pickle.dump(state, f)
        print(f"Preprocessor saved to {filepath}")

    def load_preprocessor(self, filepath):
        with open(filepath, 'rb') as f:
            state = pickle.load(f)
        self.feature_names = state.get('feature_names', [])
        print(f"Preprocessor loaded from {filepath}")

