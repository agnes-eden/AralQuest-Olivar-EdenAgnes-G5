document.addEventListener('DOMContentLoaded', () => {
    const formList = document.querySelector('#story-form-list');
    const emptyFormTemplate = document.querySelector('#empty-story-form');
    const totalForms = document.querySelector('#id_stories-TOTAL_FORMS');
    const addStoryButton = document.querySelector('#add-story');

    if (!formList || !emptyFormTemplate || !totalForms || !addStoryButton) {
        return;
    }

    addStoryButton.addEventListener('click', () => {
        const index = Number(totalForms.value);
        const formMarkup = emptyFormTemplate.innerHTML.replace(/__prefix__/g, index);
        const wrapper = document.createElement('div');
        wrapper.innerHTML = formMarkup;
        const storyForm = wrapper.firstElementChild;
        storyForm.querySelector('h2').textContent = `Story ${index + 1}`;
        formList.append(storyForm);
        totalForms.value = index + 1;
    });
});
