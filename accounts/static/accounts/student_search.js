document.addEventListener('DOMContentLoaded', () => {
    const input = document.querySelector('#id_query');
    const suggestions = document.querySelector('#student-suggestions');
    const status = document.querySelector('#student-search-status');
    const script = document.querySelector('script[data-suggestions-url]');

    if (!input || !suggestions || !status || !script) {
        return;
    }

    let debounceTimer;
    let activeRequest;

    input.addEventListener('input', () => {
        window.clearTimeout(debounceTimer);
        if (activeRequest) {
            activeRequest.abort();
        }
        suggestions.replaceChildren();

        const query = input.value.trim();
        if (!query) {
            status.textContent = '';
            return;
        }

        status.textContent = 'Searching students...';
        debounceTimer = window.setTimeout(async () => {
            activeRequest = new AbortController();
            const url = new URL(script.dataset.suggestionsUrl, window.location.origin);
            url.searchParams.set('q', query);

            try {
                const response = await fetch(url, {
                    headers: { Accept: 'application/json' },
                    signal: activeRequest.signal,
                });
                if (!response.ok) {
                    throw new Error(`Suggestion request failed with status ${response.status}`);
                }

                const data = await response.json();
                for (const suggestion of data.suggestions) {
                    const option = document.createElement('option');
                    option.value = suggestion.value;
                    option.label = suggestion.label;
                    suggestions.append(option);
                }
                status.textContent = data.suggestions.length
                    ? `${data.suggestions.length} student suggestion(s) available.`
                    : 'No unassigned students match yet.';
            } catch (error) {
                if (error.name !== 'AbortError') {
                    status.textContent = 'Suggestions are unavailable. You can still submit your search.';
                }
            }
        }, 180);
    });
});
