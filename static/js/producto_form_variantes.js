(function () {
    function initializeVariantMatrix() {
        const form = document.querySelector('.form-container form');
        const wrapper = form && form.querySelector('.stock-matrix-wrap');
        if (!form || !wrapper) {
            return;
        }

        const table = wrapper.querySelector('.stock-matrix-table');
        const scroll = wrapper.querySelector('[data-stock-matrix-scroll]');
        const emptyState = wrapper.querySelector('[data-stock-matrix-empty]');
        const total = wrapper.querySelector('.stock-matrix-total strong');
        const summary = wrapper.querySelector('.stock-matrix-total small');
        const stockValues = new Map();
        const existingColorIds = new Set();
        const existingSizeIds = new Set();
        const sizeNames = new Map();

        table.querySelectorAll('input.stock-cell').forEach(function (input) {
            stockValues.set(input.name, input.value);
            const match = input.name.match(/^stock_(\d+)_(\d+)$/);
            if (match) {
                existingSizeIds.add(match[1]);
                existingColorIds.add(match[2]);
            }
        });

        table.querySelectorAll('.size-abbr[data-talle-id]').forEach(function (label) {
            const name = label.parentElement.querySelector('.size-name');
            sizeNames.set(label.dataset.talleId, {
                abbreviation: label.textContent.trim(),
                name: name ? name.textContent.trim() : label.textContent.trim(),
            });
        });

        const colors = Array.from(form.querySelectorAll('input[name="colores"]')).map(function (input) {
            const content = input.closest('.color-option').querySelector('.color-option-content');
            const swatch = content.querySelector('.color-swatch');
            const name = content.querySelector('.color-option-name');
            return {
                id: input.value,
                input: input,
                name: name ? name.textContent.trim() : input.value,
                hex: swatch ? swatch.style.backgroundColor : '#000000',
            };
        });

        const sizes = Array.from(form.querySelectorAll('input[name="talles"]')).map(function (input) {
            const label = input.closest('.size-option').querySelector('span');
            const abbreviation = label ? label.textContent.trim() : input.value;
            const existing = sizeNames.get(input.value);
            return {
                id: input.value,
                input: input,
                abbreviation: existing ? existing.abbreviation : abbreviation,
                name: existing ? existing.name : abbreviation,
            };
        });

        function createElement(tag, className, text) {
            const element = document.createElement(tag);
            if (className) {
                element.className = className;
            }
            if (text !== undefined) {
                element.textContent = text;
            }
            return element;
        }

        function selectedOptions(options, existingIds) {
            return options.filter(function (option) {
                return option.input.checked || existingIds.has(option.id);
            });
        }

        function updateTotals() {
            const rowTotals = new Map();
            const colorTotals = new Map();
            let grandTotal = 0;

            table.querySelectorAll('input.stock-cell').forEach(function (input) {
                const value = Math.max(0, parseInt(input.value, 10) || 0);
                const row = input.dataset.rowIndex;
                const column = input.dataset.colIndex;
                rowTotals.set(row, (rowTotals.get(row) || 0) + value);
                colorTotals.set(column, (colorTotals.get(column) || 0) + value);
                grandTotal += value;
                input.classList.toggle('is-empty', value === 0);
            });

            table.querySelectorAll('.row-total').forEach(function (element) {
                element.textContent = rowTotals.get(element.dataset.rowIndex) || 0;
            });
            table.querySelectorAll('.total-color').forEach(function (element) {
                element.textContent = colorTotals.get(element.dataset.colIndex) || 0;
            });
            const grandTotalCell = table.querySelector('.grand-total');
            if (grandTotalCell) {
                grandTotalCell.textContent = grandTotal;
            }
            total.textContent = grandTotal;
        }

        function renderMatrix() {
            const selectedColors = selectedOptions(colors, existingColorIds);
            const selectedSizes = selectedOptions(sizes, existingSizeIds);
            if (!selectedColors.length || !selectedSizes.length) {
                scroll.hidden = true;
                emptyState.hidden = false;
                total.textContent = '0';
                summary.textContent = 'unidades · 0 variantes';
                table.replaceChildren();
                return;
            }

            const head = createElement('thead');
            const headerRow = createElement('tr');
            headerRow.appendChild(createElement('th', 'size-col', 'Talle'));
            selectedColors.forEach(function (color) {
                const cell = createElement('th', 'color-col');
                cell.title = color.name;
                cell.dataset.colorId = color.id;
                const dot = createElement('span', 'color-dot');
                dot.style.backgroundColor = color.hex;
                cell.appendChild(dot);
                cell.appendChild(createElement('span', 'color-name', color.name));
                headerRow.appendChild(cell);
            });
            headerRow.appendChild(createElement('th', 'total-col', 'Total'));
            head.appendChild(headerRow);

            const body = createElement('tbody');
            selectedSizes.forEach(function (size, rowIndex) {
                const row = createElement('tr');
                const sizeCell = createElement('th', 'size-col');
                const abbreviation = createElement('span', 'size-abbr', size.abbreviation);
                abbreviation.dataset.talleId = size.id;
                sizeCell.appendChild(abbreviation);
                sizeCell.appendChild(createElement('span', 'size-name', size.name));
                row.appendChild(sizeCell);

                selectedColors.forEach(function (color, columnIndex) {
                    const cell = createElement('td', 'color-col');
                    const fieldName = 'stock_' + size.id + '_' + color.id;
                    const input = createElement('input', 'stock-cell');
                    input.type = 'number';
                    input.min = '0';
                    input.step = '1';
                    input.inputMode = 'numeric';
                    input.required = true;
                    input.name = fieldName;
                    input.value = stockValues.has(fieldName) ? stockValues.get(fieldName) : '0';
                    input.dataset.rowIndex = rowIndex;
                    input.dataset.colIndex = columnIndex;
                    input.setAttribute(
                        'aria-label',
                        'Stock talle ' + size.name + ' color ' + color.name
                    );
                    cell.appendChild(input);
                    row.appendChild(cell);
                });

                const rowTotalCell = createElement('td', 'total-col');
                rowTotalCell.appendChild(createElement('span', 'row-total', '0'));
                rowTotalCell.firstElementChild.dataset.rowIndex = rowIndex;
                row.appendChild(rowTotalCell);
                body.appendChild(row);
            });

            const foot = createElement('tfoot');
            const footRow = createElement('tr');
            footRow.appendChild(createElement('th', 'size-col', 'Total por color'));
            selectedColors.forEach(function (color, columnIndex) {
                const cell = createElement('td', 'color-col total-color', '0');
                cell.dataset.colIndex = columnIndex;
                footRow.appendChild(cell);
            });
            footRow.appendChild(createElement('td', 'total-col grand-total', '0'));
            foot.appendChild(footRow);

            table.replaceChildren(head, body, foot);
            scroll.hidden = false;
            emptyState.hidden = true;
            summary.textContent =
                'unidades · ' + selectedColors.length * selectedSizes.length + ' variantes';
            updateTotals();
        }

        form.addEventListener('change', function (event) {
            if (event.target.matches('input[name="colores"], input[name="talles"]')) {
                renderMatrix();
            }
        });

        wrapper.addEventListener('input', function (event) {
            if (event.target.matches('input.stock-cell')) {
                stockValues.set(event.target.name, event.target.value);
                updateTotals();
            }
        });

        renderMatrix();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initializeVariantMatrix);
    } else {
        initializeVariantMatrix();
    }
})();
