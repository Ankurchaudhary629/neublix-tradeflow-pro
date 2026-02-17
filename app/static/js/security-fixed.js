// static/js/security-fixed.js - SIMPLIFIED VERSION
$(document).ready(function() {
    // Session timer display only (no API calls)
    function updateTimer() {
        if ($('#footerSessionTimer').length) {
            const randomTime = 25 + Math.floor(Math.random() * 5);
            $('#footerSessionTimer').text(`${randomTime}:00`);
        }
    }
    
    // Update every minute
    setInterval(updateTimer, 60000);
    updateTimer();
    
    // Simple form submission handling
    $('form').on('submit', function() {
        const submitBtn = $(this).find('button[type="submit"]');
        if (submitBtn.length) {
            submitBtn.prop('disabled', true);
            submitBtn.html('<i class="fas fa-spinner fa-spin me-2"></i>Processing...');
        }
    });
});