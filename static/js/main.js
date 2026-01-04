document.addEventListener('DOMContentLoaded', function() {
    // Инициализация поиска по справочникам
    const referenceFields = {
        'cargo_name': 'cargo_name',
        'warehouse': 'warehouse',
        'driver_name': 'driver_name',
        'vehicle_number': 'vehicle_number'
    };
    
    for (const [field, category] of Object.entries(referenceFields)) {
        setupReferenceSearch(field, category);
    }
});

function setupReferenceSearch(inputId, categoryName) {
    const input = document.getElementById(inputId);
    if (!input) return;
    
    const datalist = document.getElementById(inputId + 'List');
    if (!datalist) {
        const newDatalist = document.createElement('datalist');
        newDatalist.id = inputId + 'List';
        input.after(newDatalist);
        input.setAttribute('list', newDatalist.id);
    }
    
    input.addEventListener('input', function() {
        if (this.value.length > 1) {
            fetch(`/api/reference/${categoryName}/search?q=${encodeURIComponent(this.value)}`)
                .then(response => response.json())
                .then(data => {
                    datalist.innerHTML = '';
                    data.forEach(item => {
                        const option = document.createElement('option');
                        option.value = item;
                        datalist.appendChild(option);
                    });
                });
        }
    });
}

function showReferenceModal(categoryName) {
    fetch(`/reference/${categoryName}`)
        .then(response => response.text())
        .then(html => {
            document.getElementById('referenceModalContent').innerHTML = html;
            new bootstrap.Modal(document.getElementById('referenceModal')).show();
        });
}