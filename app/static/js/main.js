// Main JavaScript for TradeFlow Pro

$(document).ready(function() {
    console.log('TradeFlow Pro Dashboard loaded');
    
    // Initialize Bootstrap components
    $('[data-bs-toggle="tooltip"]').tooltip();
    $('[data-bs-toggle="popover"]').popover();
    
    // Auto-dismiss alerts after 5 seconds
    setTimeout(function() {
        $('.alert').alert('close');
    }, 5000);
    
    // Form validation enhancement
    $('form').on('submit', function(e) {
        let form = $(this);
        let submitBtn = form.find('button[type="submit"]');
        
        // Show loading state
        if (!submitBtn.hasClass('no-loading')) {
            submitBtn.prop('disabled', true);
            submitBtn.data('original-text', submitBtn.html());
            submitBtn.html('<i class="fas fa-spinner fa-spin me-2"></i>Processing...');
        }
    });
    
    // Sidebar active item
    $('.sidebar-item').on('click', function(e) {
        e.preventDefault();
        $('.sidebar-item').removeClass('active');
        $(this).addClass('active');
        
        // Smooth scroll to section
        const target = $(this).attr('href');
        if (target && target !== '#') {
            $('html, body').animate({
                scrollTop: $(target).offset().top - 100
            }, 500);
        }
    });
    
    // Trading form controls
    $('.order-type-btn').on('click', function() {
        $('.order-type-btn').removeClass('active');
        $(this).addClass('active');
    });
    
    // Risk level slider
    $('#riskLevel').on('input', function() {
        const value = $(this).val();
        const levels = ['Low', 'Medium', 'High'];
        $('#riskValue').text(levels[value - 1]);
    });
    
    // Market data simulation
    function simulateMarketUpdates() {
        // Update prices
        $('.market-price').each(function() {
            const current = parseFloat($(this).data('price')) || 100;
            const change = (Math.random() - 0.5) * 10;
            const newPrice = current + change;
            const isPositive = change >= 0;
            
            $(this).data('price', newPrice);
            $(this).html(`
                $${newPrice.toFixed(2)}
                <span class="badge bg-${isPositive ? 'success' : 'danger'} ms-2">
                    ${isPositive ? '+' : ''}${change.toFixed(2)}
                </span>
            `);
        });
        
        // Update latency
        const latency = Math.floor(Math.random() * 20) + 5;
        $('#latency').text(latency + 'ms');
        
        // Update online users
        const currentUsers = parseInt($('#onlineUsers').text().replace(',', '')) || 1234;
        const change = Math.floor(Math.random() * 10) - 5;
        const newUsers = Math.max(1000, currentUsers + change);
        $('#onlineUsers').text(newUsers.toLocaleString());
    }
    
    // Update market data every 3 seconds
    if ($('.market-price').length) {
        setInterval(simulateMarketUpdates, 3000);
        simulateMarketUpdates(); // Initial call
    }
    
    // Real-time clock
    function updateClock() {
        const now = new Date();
        const options = { 
            weekday: 'short', 
            year: 'numeric', 
            month: 'short', 
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit'
        };
        const timeString = now.toLocaleDateString('en-US', options);
        
        $('.live-clock').text(timeString);
    }
    
    // Update clock every second
    if ($('.live-clock').length) {
        updateClock();
        setInterval(updateClock, 1000);
    }
    
    // Portfolio value animation
    function animatePortfolioValue() {
        const valueElement = $('.portfolio-value');
        if (valueElement.length) {
            const current = parseFloat(valueElement.data('value')) || 50000;
            const change = (Math.random() - 0.5) * 1000;
            const newValue = current + change;
            
            valueElement.data('value', newValue);
            
            // Animate the number change
            $({ counter: current }).animate({ counter: newValue }, {
                duration: 1000,
                easing: 'swing',
                step: function(now) {
                    valueElement.text('$' + Math.round(now).toLocaleString());
                }
            });
        }
    }
    
    // Animate portfolio every 5 seconds
    if ($('.portfolio-value').length) {
        setInterval(animatePortfolioValue, 5000);
    }
    
    // Quick action button animations
    $('.quick-action-btn').on('mouseenter', function() {
        $(this).css({
            'transform': 'translateY(-5px)',
            'box-shadow': '0 10px 25px rgba(0,0,0,0.1)'
        });
    }).on('mouseleave', function() {
        $(this).css({
            'transform': 'translateY(0)',
            'box-shadow': '0 4px 15px rgba(0,0,0,0.05)'
        });
    });
    
    // Chart timeframe switching
    $('.chart-timeframe').on('click', function() {
        $('.chart-timeframe').removeClass('active');
        $(this).addClass('active');
        
        // Here you would typically update the chart data
        console.log('Switching to timeframe:', $(this).data('timeframe'));
    });
    
    // Trade execution
    $('.execute-trade').on('click', function() {
        const tradeType = $('.order-type-btn.active').text();
        const amount = $('#tradeAmount').val();
        const symbol = $('#tradeSymbol').val();
        
        // Show loading
        $(this).html('<i class="fas fa-spinner fa-spin me-2"></i>Executing...');
        $(this).prop('disabled', true);
        
        // Simulate API call
        setTimeout(() => {
            // Show success message
            flashMessage(`${tradeType} order for ${amount} ${symbol} executed successfully!`, 'success');
            
            // Reset button
            $(this).html('<i class="fas fa-check me-2"></i>Execute Trade');
            $(this).prop('disabled', false);
        }, 1500);
    });
    
    // Flash message function
    function flashMessage(message, type = 'info') {
        const alertHtml = `
            <div class="alert alert-${type} alert-dismissible fade show alert-custom" role="alert">
                <div class="d-flex align-items-center">
                    <i class="fas fa-${type === 'success' ? 'check-circle' : 'info-circle'} me-3"></i>
                    <div>${message}</div>
                </div>
                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            </div>
        `;
        
        $('.flash-container').append(alertHtml);
        
        // Auto-remove after 5 seconds
        setTimeout(() => {
            $('.flash-container .alert').last().alert('close');
        }, 5000);
    }
    
    // Export for debugging
    window.tradeFlow = {
        flashMessage: flashMessage,
        simulateMarketUpdates: simulateMarketUpdates
    };
});