const language = document.querySelector('#language');
const url = new URL(location);
const english = url.searchParams.get('lang') === 'en';
if (english) {
  document.documentElement.lang = 'en';
  document.title = 'Tele-Helper · Remote phone support for families';
  for (const item of document.querySelectorAll('[data-en]')) item.textContent = item.dataset.en;
  for (const item of document.querySelectorAll('[data-label-en]')) item.setAttribute('aria-label',item.dataset.labelEn);
  for (const item of document.querySelectorAll('[data-alt-en]')) item.alt = item.dataset.altEn;
  const readme = document.querySelector('#readme');
  readme.href = readme.href.replace('README.ko.md', 'README.md');
  language.textContent = '한국어';
  language.setAttribute('aria-label','한국어로 읽기');
}
language.hidden = false;
language.addEventListener('click', () => {
  if (english) url.searchParams.delete('lang');
  else url.searchParams.set('lang','en');
  url.hash = location.hash;
  location.assign(url);
});
