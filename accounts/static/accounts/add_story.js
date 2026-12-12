document.addEventListener('DOMContentLoaded', () => {
    const formList = document.querySelector('#story-form-list');
    const emptyFormTemplate = document.querySelector('#empty-story-form');
    const totalForms = document.querySelector('#id_stories-TOTAL_FORMS');
    const addStoryButton = document.querySelector('#add-story');

    if (!formList || !emptyFormTemplate || !totalForms || !addStoryButton) {
        return;
    }

    const hideDeleteField = (storyForm) => {
        const deleteCheckbox = storyForm.querySelector('input[name$="-DELETE"]');
        if (deleteCheckbox) {
            const wrapper = deleteCheckbox.closest('p');
            if (wrapper) {
                wrapper.hidden = true;
            }
        }
    };

    const isMarkedForDeletion = (storyForm) => {
        const deleteCheckbox = storyForm.querySelector('input[name$="-DELETE"]');
        return Boolean(deleteCheckbox && deleteCheckbox.checked);
    };

    const reindexForms = () => {
        const allForms = Array.from(formList.querySelectorAll('.story-form'));
        allForms.forEach((storyForm, index) => {
            storyForm.querySelectorAll('input, select, textarea, label').forEach((el) => {
                ['name', 'id', 'for'].forEach((attr) => {
                    const value = el.getAttribute(attr);
                    if (value) {
                        el.setAttribute(attr, value.replace(/stories-\d+-/g, `stories-${index}-`));
                    }
                });
            });
        });
        totalForms.value = allForms.length;
    };

    const refreshStoryControls = () => {
        const visibleForms = Array.from(formList.querySelectorAll('.story-form')).filter(
            (storyForm) => !storyForm.hidden && !isMarkedForDeletion(storyForm),
        );
        visibleForms.forEach((storyForm, index) => {
            const heading = storyForm.querySelector('h2');
            if (heading) {
                heading.textContent = `Story ${index + 1}`;
            }
            const removeBtn = storyForm.querySelector('.remove-story');
            if (removeBtn) {
                removeBtn.hidden = visibleForms.length <= 1;
            }
        });
    };

    const bindStoryForm = (storyForm) => {
        hideDeleteField(storyForm);
        const removeBtn = storyForm.querySelector('.remove-story');
        if (!removeBtn) {
            return;
        }
        removeBtn.addEventListener('click', () => {
            const visibleForms = Array.from(formList.querySelectorAll('.story-form')).filter(
                (item) => !item.hidden && !isMarkedForDeletion(item),
            );
            if (visibleForms.length <= 1) {
                return;
            }
            const idInput = storyForm.querySelector('input[name$="-id"]');
            const deleteCheckbox = storyForm.querySelector('input[name$="-DELETE"]');
            if (idInput && idInput.value && deleteCheckbox) {
                deleteCheckbox.checked = true;
                storyForm.hidden = true;
            } else {
                storyForm.remove();
                reindexForms();
            }
            refreshStoryControls();
        });
    };

    formList.querySelectorAll('.story-form').forEach((storyForm) => {
        if (isMarkedForDeletion(storyForm)) {
            storyForm.hidden = true;
        }
        bindStoryForm(storyForm);
    });
    refreshStoryControls();

    addStoryButton.addEventListener('click', () => {
        const index = Number(totalForms.value);
        const formMarkup = emptyFormTemplate.innerHTML.replace(/__prefix__/g, index);
        const wrapper = document.createElement('div');
        wrapper.innerHTML = formMarkup;
        const storyForm = wrapper.firstElementChild;
        formList.append(storyForm);
        totalForms.value = index + 1;
        bindStoryForm(storyForm);
        refreshStoryControls();
    });
});
