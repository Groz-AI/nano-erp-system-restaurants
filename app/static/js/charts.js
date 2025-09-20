/**
 * Chart.js integration for advanced reporting and analytics
 */

// Initialize charts when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    initializeCharts();
    setupRealTimeUpdates();
});

// Chart configuration defaults
Chart.defaults.font.family = 'Inter, system-ui, sans-serif';
Chart.defaults.font.size = 12;
Chart.defaults.color = '#64748b';

const chartColors = {
    primary: '#6366f1',
    success: '#10b981',
    warning: '#f59e0b',
    error: '#ef4444',
    info: '#06b6d4',
    purple: '#8b5cf6',
    pink: '#ec4899',
    gradient: {
        primary: ['#667eea', '#764ba2'],
        success: ['#84fab0', '#8fd3f4'],
        warning: ['#ffecd2', '#fcb69f'],
        error: ['#ff9a9e', '#fecfef']
    }
};

function createGradient(ctx, colors) {
    const gradient = ctx.createLinearGradient(0, 0, 0, 400);
    gradient.addColorStop(0, colors[0]);
    gradient.addColorStop(1, colors[1]);
    return gradient;
}

function initializeCharts() {
    // Sales Overview Chart
    const salesCtx = document.getElementById('salesChart');
    if (salesCtx) {
        new Chart(salesCtx, {
            type: 'line',
            data: {
                labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
                datasets: [{
                    label: 'Daily Sales',
                    data: [1200, 1900, 3000, 5000, 2000, 3000, 4500],
                    borderColor: chartColors.primary,
                    backgroundColor: createGradient(salesCtx.getContext('2d'), chartColors.gradient.primary),
                    borderWidth: 3,
                    fill: true,
                    tension: 0.4,
                    pointBackgroundColor: chartColors.primary,
                    pointBorderColor: '#ffffff',
                    pointBorderWidth: 2,
                    pointRadius: 6
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: false
                    },
                    tooltip: {
                        backgroundColor: 'rgba(0, 0, 0, 0.8)',
                        titleColor: '#ffffff',
                        bodyColor: '#ffffff',
                        borderColor: chartColors.primary,
                        borderWidth: 1,
                        cornerRadius: 8,
                        displayColors: false
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        grid: {
                            color: 'rgba(0, 0, 0, 0.1)'
                        },
                        ticks: {
                            callback: function(value) {
                                return '$' + value.toLocaleString();
                            }
                        }
                    },
                    x: {
                        grid: {
                            display: false
                        }
                    }
                }
            }
        });
    }

    // Revenue vs Expenses Chart
    const revenueCtx = document.getElementById('revenueChart');
    if (revenueCtx) {
        new Chart(revenueCtx, {
            type: 'bar',
            data: {
                labels: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun'],
                datasets: [{
                    label: 'Revenue',
                    data: [15000, 18000, 22000, 19000, 25000, 28000],
                    backgroundColor: chartColors.success,
                    borderRadius: 8,
                    borderSkipped: false
                }, {
                    label: 'Expenses',
                    data: [8000, 9500, 11000, 10500, 12000, 13500],
                    backgroundColor: chartColors.error,
                    borderRadius: 8,
                    borderSkipped: false
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'top',
                        labels: {
                            usePointStyle: true,
                            padding: 20
                        }
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        grid: {
                            color: 'rgba(0, 0, 0, 0.1)'
                        },
                        ticks: {
                            callback: function(value) {
                                return '$' + value.toLocaleString();
                            }
                        }
                    },
                    x: {
                        grid: {
                            display: false
                        }
                    }
                }
            }
        });
    }

    // Payment Methods Distribution
    const paymentCtx = document.getElementById('paymentChart');
    if (paymentCtx) {
        new Chart(paymentCtx, {
            type: 'doughnut',
            data: {
                labels: ['Cash', 'Credit Card', 'Digital Wallet', 'Bank Transfer'],
                datasets: [{
                    data: [35, 40, 15, 10],
                    backgroundColor: [
                        chartColors.success,
                        chartColors.primary,
                        chartColors.purple,
                        chartColors.info
                    ],
                    borderWidth: 0,
                    hoverOffset: 10
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: {
                            usePointStyle: true,
                            padding: 20
                        }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return context.label + ': ' + context.parsed + '%';
                            }
                        }
                    }
                },
                cutout: '60%'
            }
        });
    }

    // Top Selling Items
    const topItemsCtx = document.getElementById('topItemsChart');
    if (topItemsCtx) {
        new Chart(topItemsCtx, {
            type: 'horizontalBar',
            data: {
                labels: ['Cheeseburger', 'Fries', 'Cola', 'Chicken Wings', 'Pizza'],
                datasets: [{
                    label: 'Units Sold',
                    data: [245, 189, 167, 134, 98],
                    backgroundColor: [
                        chartColors.primary,
                        chartColors.success,
                        chartColors.warning,
                        chartColors.purple,
                        chartColors.pink
                    ],
                    borderRadius: 6,
                    borderSkipped: false
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                indexAxis: 'y',
                plugins: {
                    legend: {
                        display: false
                    }
                },
                scales: {
                    x: {
                        beginAtZero: true,
                        grid: {
                            color: 'rgba(0, 0, 0, 0.1)'
                        }
                    },
                    y: {
                        grid: {
                            display: false
                        }
                    }
                }
            }
        });
    }

    // Inventory Levels
    const inventoryCtx = document.getElementById('inventoryChart');
    if (inventoryCtx) {
        new Chart(inventoryCtx, {
            type: 'radar',
            data: {
                labels: ['Beef', 'Chicken', 'Vegetables', 'Dairy', 'Beverages', 'Condiments'],
                datasets: [{
                    label: 'Current Stock %',
                    data: [85, 92, 67, 78, 95, 88],
                    borderColor: chartColors.primary,
                    backgroundColor: chartColors.primary + '20',
                    borderWidth: 2,
                    pointBackgroundColor: chartColors.primary,
                    pointBorderColor: '#ffffff',
                    pointBorderWidth: 2
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: false
                    }
                },
                scales: {
                    r: {
                        beginAtZero: true,
                        max: 100,
                        grid: {
                            color: 'rgba(0, 0, 0, 0.1)'
                        },
                        pointLabels: {
                            font: {
                                size: 11
                            }
                        },
                        ticks: {
                            display: false
                        }
                    }
                }
            }
        });
    }
}

// Real-time updates via WebSocket
function setupRealTimeUpdates() {
    if (typeof WebSocket === 'undefined') {
        console.warn('WebSocket not supported');
        return;
    }

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/admin`;
    
    try {
        const socket = new WebSocket(wsUrl);
        
        socket.onopen = function(event) {
            console.log('Connected to real-time updates');
            showNotification('Connected to real-time updates', 'success');
        };
        
        socket.onmessage = function(event) {
            const data = JSON.parse(event.data);
            handleRealTimeUpdate(data);
        };
        
        socket.onclose = function(event) {
            console.log('Disconnected from real-time updates');
            // Attempt to reconnect after 5 seconds
            setTimeout(setupRealTimeUpdates, 5000);
        };
        
        socket.onerror = function(error) {
            console.error('WebSocket error:', error);
        };
        
        // Send periodic ping to keep connection alive
        setInterval(() => {
            if (socket.readyState === WebSocket.OPEN) {
                socket.send(JSON.stringify({ type: 'ping' }));
            }
        }, 30000);
        
    } catch (error) {
        console.error('Failed to establish WebSocket connection:', error);
    }
}

function handleRealTimeUpdate(data) {
    switch (data.type) {
        case 'order_created':
            updateSalesChart(data.data);
            showNotification(`New order #${data.data.order_id} created`, 'info');
            break;
        case 'payment_received':
            updateRevenueChart(data.data);
            showNotification(`Payment received: $${data.data.amount}`, 'success');
            break;
        case 'stock_update':
            updateInventoryChart(data.data);
            showNotification(`Stock updated: ${data.data.item_name}`, 'info');
            break;
        case 'low_stock_alert':
            showNotification(`Low stock: ${data.data.item_name}`, 'warning');
            break;
        case 'system_alert':
            showNotification(data.data.message, data.data.severity);
            break;
    }
}

function updateSalesChart(data) {
    // Update sales chart with new data
    // This would integrate with the actual chart instance
    console.log('Updating sales chart:', data);
}

function updateRevenueChart(data) {
    // Update revenue chart with new data
    console.log('Updating revenue chart:', data);
}

function updateInventoryChart(data) {
    // Update inventory chart with new data
    console.log('Updating inventory chart:', data);
}

function showNotification(message, type = 'info') {
    // Create notification element
    const notification = document.createElement('div');
    notification.className = `notification notification-${type}`;
    notification.innerHTML = `
        <div class="notification-content">
            <span class="notification-icon">${getNotificationIcon(type)}</span>
            <span class="notification-message">${message}</span>
            <button class="notification-close" onclick="this.parentElement.parentElement.remove()">×</button>
        </div>
    `;
    
    // Add to notification container
    let container = document.getElementById('notification-container');
    if (!container) {
        container = document.createElement('div');
        container.id = 'notification-container';
        container.className = 'notification-container';
        document.body.appendChild(container);
    }
    
    container.appendChild(notification);
    
    // Auto-remove after 5 seconds
    setTimeout(() => {
        if (notification.parentElement) {
            notification.remove();
        }
    }, 5000);
}

function getNotificationIcon(type) {
    const icons = {
        success: '✅',
        error: '❌',
        warning: '⚠️',
        info: 'ℹ️'
    };
    return icons[type] || icons.info;
}

// Export functions for use in other scripts
window.ChartUtils = {
    initializeCharts,
    setupRealTimeUpdates,
    showNotification
};
