// TEMPORARY FIX: Skip API calls for page navigation
window.isPageNavigation = true;

// Modify logUserAction to skip for page nav
function logUserAction(action, details = {}) {
    if (window.isPageNavigation && action === 'page_view') {
        return; // Skip page view logging
    }
    
    $.post('/api/log-action', {
        action: action,
        details: JSON.stringify(details),
        csrf_token: getCSRFToken()
    }).catch(() => {
        // Silently fail if logging fails
    });
}
// Security and session management

// CSRF Protection
function getCSRFToken() {
    return document.getElementById('csrf_token')?.value || '';
}

// Add CSRF token to all AJAX requests
$.ajaxSetup({
    beforeSend: function(xhr, settings) {
        if (!/^(GET|HEAD|OPTIONS|TRACE)$/i.test(settings.type) && !this.crossDomain) {
            xhr.setRequestHeader("X-CSRFToken", getCSRFToken());
        }
    }
});

// Session management
class SessionManager {
    constructor() {
        this.warningTime = 5 * 60; // 5 minutes in seconds
        this.logoutTime = 30 * 60; // 30 minutes in seconds
        this.warningShown = false;
        this.countdownInterval = null;
        this.timeoutInterval = null;
        
        this.init();
    }
    
    init() {
        // Start session timer
        this.startSessionTimer();
        
        // Setup modal handlers
        this.setupModalHandlers();
        
        // Prevent back button after logout
        this.preventBackNavigation();
    }
    
    startSessionTimer() {
        let remainingTime = this.logoutTime;
        
        this.timeoutInterval = setInterval(() => {
            remainingTime--;
            
            // Update footer timer
            $('#footerSessionTimer').text(this.formatTime(remainingTime));
            
            // Show warning when 5 minutes remaining
            if (remainingTime === this.warningTime && !this.warningShown) {
                this.showTimeoutWarning();
                this.warningShown = true;
            }
            
            // Logout when time is up
            if (remainingTime <= 0) {
                this.logoutDueToInactivity();
            }
        }, 1000);
    }
    
    formatTime(seconds) {
        const minutes = Math.floor(seconds / 60);
        const secs = seconds % 60;
        return `${minutes.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
    }
    
    showTimeoutWarning() {
        const modal = new bootstrap.Modal(document.getElementById('sessionTimeoutModal'));
        let countdown = this.warningTime;
        
        // Update countdown in modal
        $('#timeoutCountdown').text(this.formatTime(countdown));
        
        this.countdownInterval = setInterval(() => {
            countdown--;
            $('#timeoutCountdown').text(this.formatTime(countdown));
            
            if (countdown <= 0) {
                clearInterval(this.countdownInterval);
                modal.hide();
                this.logoutDueToInactivity();
            }
        }, 1000);
        
        modal.show();
    }
    
    setupModalHandlers() {
        $('#continueSession').on('click', () => {
            this.resetSession();
            this.hideTimeoutWarning();
        });
        
        $('#logoutNow').on('click', () => {
            this.logoutNow();
        });
        
        $('#sessionTimeoutModal').on('hidden.bs.modal', () => {
            clearInterval(this.countdownInterval);
        });
    }
    
    resetSession() {
        // Reset timers
        clearInterval(this.timeoutInterval);
        clearInterval(this.countdownInterval);
        this.warningShown = false;
        
        // Notify server about activity
        $.post('/api/activity/ping', {
            csrf_token: getCSRFToken()
        }).then(() => {
            // Restart session timer
            this.startSessionTimer();
            this.hideTimeoutWarning();
        }).catch(() => {
            // Server might be unreachable, logout
            this.logoutNow();
        });
    }
    
    hideTimeoutWarning() {
        const modal = bootstrap.Modal.getInstance(document.getElementById('sessionTimeoutModal'));
        if (modal) {
            modal.hide();
        }
        clearInterval(this.countdownInterval);
    }
    
    logoutDueToInactivity() {
        window.location.href = '/logout?reason=timeout';
    }
    
    logoutNow() {
        window.location.href = '/logout';
    }
    
    preventBackNavigation() {
        // Clear session storage on logout
        window.addEventListener('pageshow', (event) => {
            if (event.persisted) {
                window.location.reload();
            }
        });
    }
}

// Input sanitization
function sanitizeInput(input) {
    if (typeof input !== 'string') return input;
    
    // Remove potentially dangerous characters
    return input
        .replace(/<[^>]*>/g, '') // Remove HTML tags
        .replace(/[<>"'`;]/g, '') // Remove dangerous characters
        .trim();
}

// Password strength checker
class PasswordChecker {
    static checkStrength(password) {
        let score = 0;
        const requirements = [];
        
        // Length requirement
        if (password.length >= 8) {
            score += 1;
        } else {
            requirements.push('At least 8 characters');
        }
        
        // Upper case requirement
        if (/[A-Z]/.test(password)) {
            score += 1;
        } else {
            requirements.push('At least one uppercase letter');
        }
        
        // Lower case requirement
        if (/[a-z]/.test(password)) {
            score += 1;
        } else {
            requirements.push('At least one lowercase letter');
        }
        
        // Number requirement
        if (/\d/.test(password)) {
            score += 1;
        } else {
            requirements.push('At least one number');
        }
        
        // Special character requirement
        if (/[!@#$%^&*(),.?":{}|<>]/.test(password)) {
            score += 1;
        } else {
            requirements.push('At least one special character');
        }
        
        return {
            score: score,
            strength: this.getStrengthLabel(score),
            requirements: requirements,
            isValid: score >= 4 // Require at least 4 out of 5 requirements
        };
    }
    
    static getStrengthLabel(score) {
        switch(score) {
            case 0:
            case 1:
                return 'Very Weak';
            case 2:
                return 'Weak';
            case 3:
                return 'Fair';
            case 4:
                return 'Good';
            case 5:
                return 'Strong';
            default:
                return 'Very Weak';
        }
    }
}

// Form validation
function validateForm(formId, rules) {
    const form = document.getElementById(formId);
    if (!form) return true;
    
    let isValid = true;
    const errors = [];
    
    form.querySelectorAll('[data-validate]').forEach(field => {
        const value = field.value.trim();
        const fieldName = field.getAttribute('name') || field.getAttribute('id');
        
        // Required validation
        if (field.hasAttribute('required') && !value) {
            isValid = false;
            errors.push(`${fieldName} is required`);
            field.classList.add('is-invalid');
        }
        
        // Email validation
        if (field.type === 'email' && value) {
            const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            if (!emailRegex.test(value)) {
                isValid = false;
                errors.push(`${fieldName} must be a valid email`);
                field.classList.add('is-invalid');
            }
        }
        
        // Password validation
        if (field.type === 'password' && value && field.hasAttribute('data-password-strength')) {
            const result = PasswordChecker.checkStrength(value);
            if (!result.isValid) {
                isValid = false;
                errors.push(...result.requirements.map(req => `Password: ${req}`));
                field.classList.add('is-invalid');
            }
        }
        
        // Number validation
        if (field.hasAttribute('data-validate-number') && value) {
            if (isNaN(value) || parseFloat(value) <= 0) {
                isValid = false;
                errors.push(`${fieldName} must be a positive number`);
                field.classList.add('is-invalid');
            }
        }
        
        // Date validation
        if (field.type === 'date' && value) {
            const date = new Date(value);
            if (isNaN(date.getTime())) {
                isValid = false;
                errors.push(`${fieldName} must be a valid date`);
                field.classList.add('is-invalid');
            }
        }
    });
    
    // Show errors if any
    if (!isValid && errors.length > 0) {
        this.showValidationErrors(errors);
    }
    
    return isValid;
}

function showValidationErrors(errors) {
    // Remove existing error alerts
    $('.validation-errors').remove();
    
    // Create error alert
    const errorHtml = `
        <div class="alert alert-danger validation-errors">
            <h6><i class="fas fa-exclamation-triangle me-2"></i>Validation Errors</h6>
            <ul class="mb-0">
                ${errors.map(error => `<li>${error}</li>`).join('')}
            </ul>
        </div>
    `;
    
    // Insert at the beginning of the form or flash container
    $('.flash-container').append(errorHtml);
    
    // Scroll to errors
    $('html, body').animate({
        scrollTop: $('.validation-errors').offset().top - 100
    }, 500);
}

// Initialize when document is ready
$(document).ready(function() {
    // Initialize session manager
    window.sessionManager = new SessionManager();
    
    // Sanitize all form inputs on submit
    $('form').on('submit', function(e) {
        // Sanitize all text inputs
        $(this).find('input[type="text"], input[type="email"], textarea').each(function() {
            $(this).val(sanitizeInput($(this).val()));
        });
    });
    
    // Real-time password strength indicator
    $('input[data-password-strength]').on('input', function() {
        const password = $(this).val();
        const result = PasswordChecker.checkStrength(password);
        
        // Update strength indicator
        const indicator = $(this).closest('.form-group').find('.password-strength');
        if (indicator.length) {
            indicator.text(`Strength: ${result.strength}`);
            indicator.removeClass('text-danger text-warning text-info text-success');
            
            switch(result.score) {
                case 0:
                case 1:
                    indicator.addClass('text-danger');
                    break;
                case 2:
                    indicator.addClass('text-warning');
                    break;
                case 3:
                    indicator.addClass('text-info');
                    break;
                case 4:
                case 5:
                    indicator.addClass('text-success');
                    break;
            }
        }
    });
    
    // Prevent form double submission
    $('form').on('submit', function() {
        const submitBtn = $(this).find('button[type="submit"]');
        if (submitBtn.length) {
            submitBtn.prop('disabled', true);
            submitBtn.html('<i class="fas fa-spinner fa-spin me-2"></i>Processing...');
            
            // Re-enable after 10 seconds in case of error
            setTimeout(() => {
                submitBtn.prop('disabled', false);
                submitBtn.html(submitBtn.data('original-text') || 'Submit');
            }, 10000);
        }
    });
    
    // Log important user actions
    function logUserAction(action, details = {}) {
        $.post('/api/log-action', {
            action: action,
            details: JSON.stringify(details),
            csrf_token: getCSRFToken()
        }).catch(() => {
            // Silently fail if logging fails
        });
    }
    
    // Log page views
    logUserAction('page_view', {
        page: window.location.pathname,
        title: document.title
    });
    
    // Log form submissions
    $('form').on('submit', function() {
        const formId = $(this).attr('id') || 'unknown_form';
        logUserAction('form_submit', {
            form: formId,
            action: $(this).attr('action')
        });
    });
    
    // Prevent copy-paste of sensitive data
    $('input[type="password"], input[data-sensitive]').on('copy paste cut', function(e) {
        e.preventDefault();
        return false;
    });
    
    // Auto-logout on browser/tab close
    window.addEventListener('beforeunload', function() {
        // Send logout request
        navigator.sendBeacon('/api/logout-beacon', JSON.stringify({
            csrf_token: getCSRFToken()
        }));
    });
});

// Export for testing
if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
        PasswordChecker,
        sanitizeInput,
        validateForm
    };
}