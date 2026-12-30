document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('dict-form');
    const category = document.getElementById('category');
    const subcat = document.getElementById('subcategory');

    category.addEventListener('change', () => {
        if (category.value) {
            subcat.disabled = false;
        } else {
            subcat.value = '';
            subcat.disabled = true;
        }
        form.submit();
    });

    subcat.addEventListener('change', () => {
        form.submit();
    });
});
