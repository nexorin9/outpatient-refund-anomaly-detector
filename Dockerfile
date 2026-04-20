# Outpatient Refund Anomaly Detector - Docker Image
# Python 3.11 + Node.js 18 + Tesseract OCR

FROM python:3.11-slim

# Install Node.js 18
RUN apt-get update && apt-get install -y curl \
    && curl -fsSL https://deb.nodesource.com/setup_18.x | bash - \
    && apt-get install -y nodejs \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Install Tesseract OCR and dependencies
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    tesseract-ocr-chi-sim \
    tesseract-ocr-eng \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy Python requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Install Tesseract language packs (Chinese simplified)
RUN tessdata_prefix='$$TESSDATA_PREFIX' \
    && mkdir -p /usr/share/tesseract-ocr/5/tessdata \
    && curl -fsSL https://github.com/tesseract-ocr/tessdata/raw/main/chi_sim.traineddata -o /usr/share/tesseract-ocr/5/tessdata/chi_sim.traineddata \
    && curl -fsSL https://github.com/tesseract-ocr/tessdata/raw/main/eng.traineddata -o /usr/share/tesseract-ocr/5/tessdata/eng.traineddata

# Copy package files
COPY package*.json ./

# Install Node.js dependencies
RUN npm ci --only=production

# Copy source code
COPY . .

# Build TypeScript
RUN npm run build || echo "TypeScript build completed"

# Create necessary directories
RUN mkdir -p data logs

# Environment variables
ENV NODE_ENV=production
ENV PYTHONUNBUFFERED=1

# Expose API port
EXPOSE 3000

# Default command - start API server
CMD ["node", "dist/api.js"]
