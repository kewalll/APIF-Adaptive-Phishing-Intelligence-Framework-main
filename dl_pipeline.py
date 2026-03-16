import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score
from typing import List, Optional, Dict
import warnings
warnings.filterwarnings('ignore')

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"Using device: {device}")

class TextDataset(Dataset):
    def __init__(self, X, y):
        self.X = torch.FloatTensor(X)
        self.y = torch.LongTensor(y)

    def __len__(self):
        return len(self.X)

    def __getitem__(self, idx):
        return self.X[idx], self.y[idx]

class PhishingDNN(nn.Module):
    def __init__(self, input_size):
        super(PhishingDNN, self).__init__()

        self.network = nn.Sequential(
            nn.Linear(input_size, 128),
            nn.ReLU(),
            nn.Dropout(0.5),

            nn.Linear(128, 64),
            nn.ReLU(),
            nn.Dropout(0.4),

            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Dropout(0.3),

            nn.Linear(32, 2)
        )

    def forward(self, x):
        return self.network(x)

class DLPipeline:
    def __init__(self, model_type='bilstm', max_sequence_length=1000):
        self.model_type = model_type
        self.model = None
        self.is_trained = False
        self.input_size = None
        self.feature_names = None

    def train(self, X: np.ndarray, y: np.ndarray, feature_names: Optional[List[str]] = None, epochs=15):
        print("\nTraining DL Pipeline...")

        self.feature_names = feature_names
        self.input_size = X.shape[1]

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )

        train_dataset = TextDataset(X_train, y_train)
        test_dataset = TextDataset(X_test, y_test)

        train_loader = DataLoader(train_dataset, batch_size=64, shuffle=True)
        test_loader = DataLoader(test_dataset, batch_size=64, shuffle=False)

        self.model = PhishingDNN(self.input_size).to(device)

        criterion = nn.CrossEntropyLoss()
        optimizer = optim.Adam(self.model.parameters(), lr=0.0005, weight_decay=1e-4)

        for epoch in range(epochs):
            self.model.train()
            train_loss = 0.0
            train_correct = 0
            train_total = 0

            for batch_X, batch_y in train_loader:
                batch_X, batch_y = batch_X.to(device), batch_y.to(device)

                optimizer.zero_grad()
                outputs = self.model(batch_X)
                loss = criterion(outputs, batch_y)
                loss.backward()
                optimizer.step()

                train_loss += loss.item()
                _, predicted = torch.max(outputs.data, 1)
                train_total += batch_y.size(0)
                train_correct += (predicted == batch_y).sum().item()

            train_acc = 100 * train_correct / train_total

            self.model.eval()
            val_loss = 0.0
            val_correct = 0
            val_total = 0
            all_probs = []
            all_labels = []

            with torch.no_grad():
                for batch_X, batch_y in test_loader:
                    batch_X, batch_y = batch_X.to(device), batch_y.to(device)

                    outputs = self.model(batch_X)
                    loss = criterion(outputs, batch_y)

                    val_loss += loss.item()
                    _, predicted = torch.max(outputs.data, 1)
                    val_total += batch_y.size(0)
                    val_correct += (predicted == batch_y).sum().item()

                    probs = torch.softmax(outputs, dim=1)[:, 1]
                    all_probs.extend(probs.cpu().numpy())
                    all_labels.extend(batch_y.cpu().numpy())

            val_acc = 100 * val_correct / val_total
            val_auc = roc_auc_score(all_labels, all_probs)

            if (epoch + 1) % 3 == 0:
                print(f"  Epoch [{epoch+1}/{epochs}] - Train Acc: {train_acc:.2f}%, Val Acc: {val_acc:.2f}%, Val AUC: {val_auc:.4f}")

        print(f"  Final Val AUC: {val_auc:.4f}")

        self.is_trained = True
        return {'test_auc': val_auc}

    def predict(self, X: np.ndarray):
        if not self.is_trained:
            raise ValueError("Model not trained yet!")

        self.model.eval()
        X_tensor = torch.FloatTensor(X).to(device)

        predictions = []
        probabilities = []

        with torch.no_grad():
            batch_size = 64
            for i in range(0, len(X_tensor), batch_size):
                batch = X_tensor[i:i+batch_size]
                outputs = self.model(batch)
                probs = torch.softmax(outputs, dim=1)[:, 1]
                preds = (probs > 0.5).long()

                predictions.extend(preds.cpu().numpy())
                probabilities.extend(probs.cpu().numpy())

        return np.array(predictions), np.array(probabilities)

    def save_model(self, filepath):
        torch.save({
            'model_state_dict': self.model.state_dict(),
            'input_size': self.input_size,
            'model_type': self.model_type,
            'feature_names': self.feature_names,
            'is_trained': self.is_trained
        }, filepath)
        print(f"DL model saved to {filepath}")

    def load_model(self, filepath):
        checkpoint = torch.load(filepath, map_location=device)
        self.input_size = checkpoint['input_size']
        self.model_type = checkpoint.get('model_type', 'bilstm')
        self.feature_names = checkpoint.get('feature_names')
        self.is_trained = checkpoint.get('is_trained', True)

        self.model = PhishingDNN(self.input_size).to(device)
        self.model.load_state_dict(checkpoint['model_state_dict'])

        print(f"DL model loaded from {filepath}")

