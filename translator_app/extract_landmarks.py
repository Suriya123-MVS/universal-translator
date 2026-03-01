# extract_landmarks.py
import os
import cv2
import csv
import mediapipe as mp

mp_hands = mp.solutions.hands
hands = mp_hands.Hands(static_image_mode=True, max_num_hands=1)
DATA_DIR = 'dataset'  # subfolders like dataset/Hello/*.jpg

out_file = 'landmarks_dataset.csv'
samples = 0

with open(out_file, 'w', newline='') as csvfile:
    writer = csv.writer(csvfile)
    # walk dataset
    for label in os.listdir(DATA_DIR):
        label_dir = os.path.join(DATA_DIR, label)
        if not os.path.isdir(label_dir):
            continue
        for fname in os.listdir(label_dir):
            if not fname.lower().endswith(('.png', '.jpg', '.jpeg')):
                continue
            path = os.path.join(label_dir, fname)
            img = cv2.imread(path)
            if img is None:
                continue
            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            res = hands.process(img_rgb)
            if not res.multi_hand_landmarks:
                continue
            lm = res.multi_hand_landmarks[0]
            row = []
            for p in lm.landmark:
                row += [p.x, p.y, p.z]
            row.append(label)
            writer.writerow(row)
            samples += 1

print("Wrote", samples, "samples to", out_file)
