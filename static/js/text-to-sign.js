// Text to Sign Language JavaScript

class TextToSignConverter {
    constructor() {
        this.currentGestures = [];
        this.isAnimating = false;
        this.animationIndex = 0;
        this.initializeElements();
        this.bindEvents();
    }

    initializeElements() {
        this.textInput = document.getElementById('textInput');
        this.convertBtn = document.getElementById('convertText');
        this.clearBtn = document.getElementById('clearText');
        this.signAnimationArea = document.getElementById('signAnimationArea');
        this.signControls = document.getElementById('signControls');
        this.playBtn = document.getElementById('playAnimation');
        this.pauseBtn = document.getElementById('pauseAnimation');
        this.resetBtn = document.getElementById('resetAnimation');
        this.signResults = document.getElementById('signResults');
    }

    bindEvents() {
        this.convertBtn.addEventListener('click', () => this.convertText());
        this.clearBtn.addEventListener('click', () => this.clearText());
        this.playBtn.addEventListener('click', () => this.playAnimation());
        this.pauseBtn.addEventListener('click', () => this.pauseAnimation());
        this.resetBtn.addEventListener('click', () => this.resetAnimation());
    }

    async convertText() {
        const text = this.textInput.value.trim();
        if (!text) {
            this.showError('Please enter some text to convert.');
            return;
        }

        this.convertBtn.disabled = true;
        this.convertBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Converting...';

        try {
            const result = await API.convertTextToSign(text);
            this.handleConversionResult(result);
        } catch (error) {
            this.showError('Failed to convert text. Please try again.');
        } finally {
            this.convertBtn.disabled = false;
            this.convertBtn.innerHTML = '<i class="fas fa-hands"></i> Convert to Sign Language';
        }
    }

    handleConversionResult(result) {
        if (result.status === 'success') {
            this.currentGestures = result.sign_gestures;
            this.displaySignGestures();
            this.showSignControls();
            this.showSuccess('Text converted to sign language successfully!');
        } else {
            this.showError(result.message || 'Conversion failed. Please try again.');
        }
    }

    displaySignGestures() {
        // Clear previous content
        this.signAnimationArea.innerHTML = '';
        this.signResults.innerHTML = '';

        if (this.currentGestures.length === 0) {
            this.signAnimationArea.innerHTML = `
                <div class="sign-placeholder">
                    <i class="fas fa-hands"></i>
                    <p>No recognizable signs found in the text</p>
                </div>
            `;
            return;
        }

        // Create sign animation area
        const signContainer = document.createElement('div');
        signContainer.className = 'sign-gestures-container';
        
        this.currentGestures.forEach((gesture, index) => {
            const signElement = document.createElement('div');
            signElement.className = 'sign-gesture';
            signElement.innerHTML = `
                <div class="gesture-icon">${gesture.gesture}</div>
                <div class="gesture-word">${gesture.word}</div>
            `;
            signElement.style.animationDelay = `${index * 0.5}s`;
            signContainer.appendChild(signElement);
        });

        this.signAnimationArea.appendChild(signContainer);

        // Create results breakdown
        const breakdownContainer = document.createElement('div');
        breakdownContainer.className = 'sign-breakdown';
        
        this.currentGestures.forEach(gesture => {
            const gestureItem = document.createElement('div');
            gestureItem.className = 'breakdown-item';
            gestureItem.innerHTML = `
                <div class="breakdown-gesture">${gesture.gesture}</div>
                <div class="breakdown-info">
                    <h4>${gesture.word}</h4>
                    <p>${gesture.description}</p>
                </div>
            `;
            breakdownContainer.appendChild(gestureItem);
        });

        this.signResults.appendChild(breakdownContainer);
    }

    showSignControls() {
        this.signControls.style.display = 'flex';
    }

    playAnimation() {
        if (this.currentGestures.length === 0) return;

        this.isAnimating = true;
        this.playBtn.disabled = true;
        this.pauseBtn.disabled = false;

        const gestures = this.signAnimationArea.querySelectorAll('.sign-gesture');
        gestures.forEach((gesture, index) => {
            gesture.style.animation = 'none';
            setTimeout(() => {
                gesture.style.animation = 'signPulse 1s ease-in-out';
            }, index * 1000);
        });

        // Auto-pause after animation
        setTimeout(() => {
            this.pauseAnimation();
        }, this.currentGestures.length * 1000);
    }

    pauseAnimation() {
        this.isAnimating = false;
        this.playBtn.disabled = false;
        this.pauseBtn.disabled = true;

        const gestures = this.signAnimationArea.querySelectorAll('.sign-gesture');
        gestures.forEach(gesture => {
            gesture.style.animation = 'none';
        });
    }

    resetAnimation() {
        this.pauseAnimation();
        this.displaySignGestures();
    }

    clearText() {
        this.textInput.value = '';
        this.signAnimationArea.innerHTML = `
            <div class="sign-placeholder">
                <i class="fas fa-hands"></i>
                <p>Sign language gestures will appear here</p>
            </div>
        `;
        this.signResults.innerHTML = `
            <div class="sign-breakdown">
                <p>Enter text above to see the sign language breakdown</p>
            </div>
        `;
        this.signControls.style.display = 'none';
        this.currentGestures = [];
    }

    showSuccess(message) {
        this.showNotification(message, 'success');
    }

    showError(message) {
        this.showNotification(message, 'error');
    }

    showNotification(message, type) {
        // Remove existing notifications
        const existing = document.querySelector('.notification');
        if (existing) {
            existing.remove();
        }

        const notification = document.createElement('div');
        notification.className = `notification notification-${type}`;
        notification.innerHTML = `
            <div class="notification-content">
                <i class="fas fa-${type === 'success' ? 'check-circle' : 'exclamation-circle'}"></i>
                <span>${message}</span>
            </div>
        `;

        // Add notification styles
        notification.style.cssText = `
            position: fixed;
            top: 20px;
            right: 20px;
            background: ${type === 'success' ? '#4ecdc4' : '#ff6b6b'};
            color: white;
            padding: 1rem 1.5rem;
            border-radius: 10px;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.2);
            z-index: 10000;
            animation: slideIn 0.3s ease;
        `;

        document.body.appendChild(notification);

        // Auto remove after 5 seconds
        setTimeout(() => {
            notification.style.animation = 'slideOut 0.3s ease';
            setTimeout(() => notification.remove(), 300);
        }, 5000);
    }
}

// Initialize when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    new TextToSignConverter();
    
    // Add sign animation styles
    const style = document.createElement('style');
    style.textContent = `
        .sign-gestures-container {
            display: flex;
            flex-wrap: wrap;
            gap: 1rem;
            justify-content: center;
            align-items: center;
            min-height: 200px;
        }
        
        .sign-gesture {
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 1rem;
            background: linear-gradient(45deg, #667eea, #764ba2);
            border-radius: 15px;
            color: white;
            box-shadow: 0 4px 15px rgba(102, 126, 234, 0.3);
            transition: transform 0.3s ease;
        }
        
        .sign-gesture:hover {
            transform: scale(1.05);
        }
        
        .gesture-icon {
            font-size: 3rem;
            margin-bottom: 0.5rem;
        }
        
        .gesture-word {
            font-weight: 600;
            text-transform: capitalize;
        }
        
        @keyframes signPulse {
            0%, 100% { transform: scale(1); }
            50% { transform: scale(1.2); }
        }
        
        .sign-breakdown {
            display: flex;
            flex-direction: column;
            gap: 1rem;
        }
        
        .breakdown-item {
            display: flex;
            align-items: center;
            gap: 1rem;
            padding: 1rem;
            background: #f8f9fa;
            border-radius: 10px;
            border-left: 4px solid #667eea;
        }
        
        .breakdown-gesture {
            font-size: 2rem;
            min-width: 60px;
            text-align: center;
        }
        
        .breakdown-info h4 {
            margin: 0 0 0.25rem 0;
            color: #333;
            font-weight: 600;
        }
        
        .breakdown-info p {
            margin: 0;
            color: #666;
            font-size: 0.9rem;
        }
        
        .sign-guide {
            padding: 60px 0;
            background: #f8f9fa;
        }
        
        .gesture-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 2rem;
            margin-top: 2rem;
        }
        
        .gesture-item {
            display: flex;
            align-items: center;
            gap: 1rem;
            padding: 1.5rem;
            background: white;
            border-radius: 15px;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
            transition: transform 0.3s ease;
        }
        
        .gesture-item:hover {
            transform: translateY(-5px);
        }
        
        .gesture-icon {
            font-size: 2.5rem;
            min-width: 60px;
            text-align: center;
        }
        
        .gesture-info h3 {
            margin: 0 0 0.5rem 0;
            color: #333;
            font-weight: 600;
        }
        
        .gesture-info p {
            margin: 0;
            color: #666;
            font-size: 0.9rem;
        }
    `;
    document.head.appendChild(style);
});
