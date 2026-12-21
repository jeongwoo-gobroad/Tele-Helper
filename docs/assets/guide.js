const language = document.querySelector('#language');
const url = new URL(location);
const english = url.searchParams.get('lang') === 'en';
if (english) {
  document.documentElement.lang = 'en';
  document.title = 'Tele-Helper 1.1.0 · Remote phone support for families';
  document.querySelector('meta[name="description"]').content =
    'Explore Tele-Helper 1.1.0 for families. AI looks at the phone and checks the web only when unsure. Try English and Japanese practice with feedback in Korean.';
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
  const url = new URL(location);
  if (english) url.searchParams.delete('lang');
  else url.searchParams.set('lang','en');
  url.hash = location.hash;
  location.assign(url);
});

const label = (ko, en) => english ? en : ko;
const assistExamples = [
  {
    id: 'assist', source: label('네이버 AI 탭', 'NAVER AI tab'), owner: 'NAVER Corp.',
    url: 'https://navercorp.com/media/pressReleasesDetail?seq=10034429',
    title: label('“추천해 준 가게 위치를 지도만 크게 펼쳐서 보고 싶어요.”', '“How do I enlarge the map of the restaurants NAVER suggested?”')
  },
  {
    id: 'assist-os', source: 'Apple iOS 27', owner: 'Apple Inc.',
    url: 'https://support.apple.com/en-us/127452',
    title: label('“아이폰에서 소셜 미디어 항목 설명만 보려면 어디를 눌러요?”', '“Where do I tap on my iPhone to see just the description of Social Media?”')
  }
];
const screens = [
  {
    id: 'home', icon: 'menu', name: label('홈', 'Home'),
    title: label('어떤 도움이 필요하세요?', 'What would you like help with?'),
    steps: [
      label('이 홈 화면에서 원하는 메뉴를 직접 눌러 보세요. 여덟 가지 메뉴의 예시가 열려요.', 'Tap a tile in this picture to explore any of the eight home menus.'),
      label('가족에게 묻고 싶다면 ‘지원받기’를, 나중에 통화하려면 ‘지원예약’을 골라요.', 'Choose family support to talk now or request a call for later.'),
      label('화살표로 화면을 넘기며 AI 안내와 가족이 쓰는 웹 도우미도 살펴보세요.', 'Use the arrows to see how AI guidance and the family helper work.')
    ],
    related: 'remote', action: label('가족과 사진 찾기', 'Find a photo together')
  },
  {
    id: 'remote', icon: 'headset', name: label('정우한테 지원받기', 'Family support'),
    title: label('“사진은 어디에서 봐?”', '“Where are my photos?”'),
    steps: [
      label('비밀번호나 개인 정보를 가리고 ‘동의하고 연결하기’를 눌러 통화를 시작해요.', 'Hide private information and tap ‘동의하고 연결하기’ to share the phone view and start a call.'),
      label('가족이 사진 앱에 빨간 테두리를 쳤어요. 아래 메모를 읽고 휴대폰에서 분홍색 사진 그림을 눌러요.', 'Your helper marks Photos in red. Read the note, then tap the pink icon on your phone.'),
      label('‘공유 끝내기’나 홈을 누르면 공유가 끝나요. 통화 요약은 지원 이력에서 다시 볼 수 있어요.', 'End sharing or tap Home to stop. Revisit the call summary in History.')
    ],
    related: 'helper', action: label('가족 쪽 화면 보기', 'See the helper’s view')
  },
  {
    id: 'reserve', icon: 'calendar', name: label('정우한테 지원예약', 'Request a call'),
    title: label('내일 오전에 전화 부탁하기', 'Ask for a call tomorrow morning'),
    steps: [
      label('더하기와 빼기로 날짜와 시간을 골라요. 한국 시간 기준으로 30분씩 조절해요.', 'Use plus and minus to pick a date and time in Korea, in 30-minute steps.'),
      label('“손주 사진을 가족에게 보내고 싶어요”라고 말해요. 화면의 글이 다르면 ‘다시 말하기’를 눌러요.', 'Say “I’d like to send photos to the family.” Check the text and record it again if needed.'),
      label('예약 요청을 누르면 연결한 Gmail 계정으로 메일을 보내요. 가족의 답장을 받아 시간을 확정해요.', 'Send the request through your linked Gmail account. Wait for a reply to confirm the time.')
    ],
    related: 'assist', action: label('기다리는 동안 AI에 묻기', 'Try AI while you wait')
  },
  {
    id: 'assist', icon: 'focus', name: label('AI한테 지원받기', 'AI phone help'), examples: assistExamples,
    steps: [
      label('하고 싶은 일을 말해 보세요. AI가 웹 검색 없이 휴대폰 화면 원본과 격자 사진을 보고 기기에 답과 확신도를 보내요.', 'Say what you want to do. AI checks the original phone image and a grid copy, then returns an answer and a confidence estimate to the app without searching.'),
      label('확신도가 기준보다 낮을 때만 웹에서 답을 다시 확인해요. 자료가 나오면 ‘QR코드 표시하기’를 누르고 휴대폰으로 코드를 비춰 보세요.', 'AI checks the answer online only if confidence is below the cutoff. If sources are available, tap ‘QR코드 표시하기’ and scan the code to read one.'),
      label('표시와 안내가 같은 곳을 가리키는지 확인하고 휴대폰에서 눌러요. 다르면 누르지 말고 ‘잘 안돼요’를 골라요.', 'Check that the mark and the instructions agree before tapping your phone. If they differ, choose “잘 안돼요” (It didn’t work).')
    ],
    related: 'history', action: label('저장한 해결 방법 보기', 'Review the saved steps')
  },
  {
    id: 'chat', icon: 'speech', name: label('AI와 대화하기', 'AI chat'),
    title: label('숫자를 비교하고 출처 확인하기', 'Compare numbers and check sources'),
    steps: [
      label('‘웹 참고’로 검색을 요청하고, 복잡한 비교에는 ‘깊은 사고’도 켜 보세요. 숫자는 막대그래프로 비교할 수 있어요.', 'Check ‘웹 참고’ to require a search. For complex comparisons, turn on Deep thinking too. Bar charts help compare numbers.'),
      label('“쿠팡은 얼마예요?”라고 물어보세요. 공개 상품 페이지에서 현재가를 확인할 수 있는지 알려 줘요. 배송비와 쿠폰·회원 할인도 살펴보세요.', 'Ask for a price on Coupang. AI tells you if it can verify a current price on a public product page. Check shipping, coupons and membership discounts too.'),
      label('답변 아래 ‘QR코드 표시하기’를 누르면 접힌 코드가 펼쳐져요. 휴대폰 카메라로 비춰 원문을 확인해요.', 'Choose ‘QR코드 표시하기’ below the answer to reveal the code. Scan it with your phone to read the source.')
    ],
    related: 'history', action: label('지난 대화와 출처 찾기', 'Find past chats and sources')
  },
  {
    id: 'learn', icon: 'book', name: label('AI와 외국어 학습하기', 'Language practice'),
    examples: [
      {
        id: 'learn', caption: label('학습 설정', 'Setup'),
        alt: label('학습과 실제 회화 중 하나를 정하고 영어 또는 일본어를 고르는 예시', 'Choose Study or Conversation and pick English or Japanese in the Korean app'),
        title: label('어떤 언어로 연습할까요?', 'Which language would you like to practise?'),
        steps: [
          label('‘학습’과 ‘실제 회화’ 중 하나를 고른 뒤 영어 또는 일본어를 눌러요. 국기와 언어 이름을 확인하세요.', 'Choose Study or Conversation, then English or Japanese. Check the flag and language name.'),
          label('난이도는 초급·하·중 세 단계예요. 식당 주문, 길 묻기 등 여덟 가지 상황 중 하나를 골라요.', 'Choose one of three levels and eight situations, such as ordering a meal or asking for directions.'),
          label('‘웹 참고’와 ‘깊은 사고’는 상황을 고르기 전에도, 대화 중에도 바꿀 수 있어요.', 'You can change Use the web and Deep thinking before choosing a situation or during a conversation.')
        ],
        related: 'learn-study', action: label('일본어로 길 묻기', 'Ask for directions in Japanese')
      },
      {
        id: 'learn-study', caption: label('학습', 'Study'),
        title: label('“역은 어디예요?”', '“Where is the station?”'),
        alt: label('일본어 초급 학습에서 길을 묻고 한국어 뜻을 확인하는 예시', 'A beginner Japanese lesson with directions and Korean explanations'),
        steps: [
          label('‘학습’에서 일본어, 초급, 길 묻기를 고른 예시예요. 국기와 언어 이름을 확인하세요.', 'This example uses beginner Japanese and the directions scenario in Study. Check the flag and language name.'),
          label('“駅はどこですか。”라고 물어보세요. “駅はまっすぐ行ったところです。”는 곧장 가면 역이 나온다는 뜻이에요.', 'Ask “駅はどこですか。” The reply “駅はまっすぐ行ったところです。” means the station is straight ahead.'),
          label('한국어 설명을 읽고 따라 말해 보세요. 말이 너무 빠르면 설정에서 AI가 읽는 속도를 낮출 수 있어요.', 'Read the Korean explanation and try saying it aloud. Slow the AI voice down in Settings if you need more time.')
        ],
        related: 'learn-conversation', action: label('영어 회화 예시 보기', 'See conversation practice in English')
      },
      {
        id: 'learn-conversation', caption: label('실제 회화', 'Conversation'),
        title: label('호텔에서 영어로 체크인하기', 'Check in at a hotel in English'),
        alt: label('호텔 직원 역할의 AI가 객실 키 카드를 몇 장 드릴지 영어로 묻는 화면', 'The AI receptionist asks how many key cards you need'),
        steps: [
          label('‘실제 회화’에서 AI는 고른 언어로만 대답해요. 여기서는 호텔 직원 역할을 맡아요.', 'In Conversation, AI replies only in your chosen language. Here it plays a hotel receptionist.'),
          label('객실 키 카드를 몇 장 드릴지 물으면 “Two, please.”라고 답해 보세요. 실제 이름이나 번호는 말하지 마세요.', 'When asked how many key cards you need, try “Two, please.” Keep your real name and numbers private.'),
          label('한 번 이상 말을 주고받은 뒤 ‘회화 끝내고 한국어 리뷰 보기’를 눌러요.', 'After at least one exchange, tap ‘회화 끝내고 한국어 리뷰 보기’ to finish and get feedback in Korean.')
        ],
        related: 'learn-review', action: label('한국어 리뷰 읽기', 'Read the review in Korean')
      },
      {
        id: 'learn-review', caption: label('한국어 리뷰', 'Review in Korean'),
        title: label('객실 키 카드 두 장을 부탁하려면?', 'How do I ask for two key cards?'),
        alt: label('한국어 조언과 객실 키 카드를 부탁하는 영어 문장, 그 뜻을 나란히 보여 주는 화면', 'Korean feedback, an English request for two key cards and its translation'),
        steps: [
          label('이 대화에서는 “Hello, I have a reservation.”으로 예약 사실을 자연스럽게 알린 점을 짚어 줘요.', 'The review notes that “Hello, I have a reservation.” sounded natural.'),
          label('다음에 쓸 표현은 “Could I have two key cards, please?”예요. 바로 아래에 한국어 뜻이 나와요.', 'Try “Could I have two key cards, please?” The Korean meaning appears just below it.'),
          label('다시 연습하려면 ‘다른 상황 고르기’를 눌러요.', 'Tap ‘다른 상황 고르기’ to practise another situation.')
        ],
        related: 'voice', action: label('AI가 말하는 속도 바꾸기', 'Adjust the speaking speed')
      }
    ]
  },
  {
    id: 'history', icon: 'note', name: label('지원 이력 보기', 'History'),
    title: label('다시 보고 싶은 도움 찾기', 'Revisit a solution'),
    steps: [
      label('날짜와 제목을 보고 지난 통화, 예약 요청, AI 안내나 대화, 외국어 연습을 찾아요.', 'Look up calls, scheduling requests, AI help, chats and language practice by date and topic.'),
      label('‘휴대전화에서 사진 찾기’처럼 원하는 제목을 누르면 그때 받은 안내를 다시 읽을 수 있어요.', 'Select a title like “Finding photos on my phone” to review the guidance.'),
      label('웹 출처가 있는 기록은 주소별 QR 코드가 접혀 있어요. 필요한 것만 펼쳐서 확인해요.', 'Saved web sources have a collapsed QR code for each address. Expand the one you need.')
    ],
    related: 'chat', action: label('웹 참고 대화 보기', 'Explore web chat')
  },
  {
    id: 'settings', icon: 'adjust', name: label('설정', 'Settings'),
    title: label('화면과 AI 제안 시점 바꾸기', 'Adjust the display and AI prompts'),
    steps: [
      label('라이트·다크·자동을 골라요. 자동은 기본적으로 대구에서 해가 뜨고 지는 시각을 따라요.', 'Choose Light, Dark or Auto. Auto follows sunrise and sunset in Daegu by default.'),
      label('화면이 어두워질 때까지 기다릴 시간과 글자 크기, 기기 소리, 마이크 증폭을 조절해요. 바꾸면 바로 저장돼요.', 'Set the dimming delay, text size, device volume and microphone gain. Changes are saved immediately.'),
      label('AI 지원에서 ‘잘 안돼요’로 몇 번 연속 답하면 ‘깊은 사고’를 제안할지 정해요. 기본은 2회예요. 1~10회로 바꾸거나 0회로 제안만 끌 수 있어요.', 'Choose how many times in a row you answer “It didn’t work” before phone help offers Deep thinking. Choose 1–10 replies (default 2), or 0 to turn off suggestions.')
    ],
    related: 'voice', action: label('AI 목소리 설정 열기', 'Explore voice settings')
  },
  {
    id: 'voice', icon: 'sound', name: label('AI 목소리 설정', 'AI voice'),
    title: label('천천히, 듣기 좋은 크기로', 'Listen at your own pace'),
    steps: [
      label('여섯 가지 목소리 중 하나를 골라 ‘목소리 미리 듣기’로 들어 보세요.', 'Select one of six voices and use Preview to hear a sample on the device.'),
      label('예시에서는 기본 속도보다 조금 느리게 90%로, 목소리 크기는 80%로 맞췄어요.', 'This example uses a slightly slower speed of 90% and a voice volume of 80%.'),
      label('AI 음성만 바뀌어서 가족과 통화하는 소리는 그대로예요.', 'These controls change the AI voice independently of the call volume.')
    ],
    related: 'settings', action: label('설정으로 돌아가기', 'Return to Settings')
  },
  {
    id: 'shutdown', icon: 'power', name: label('종료', 'Shut down'),
    title: label('기기를 끄기 전에 확인하기', 'Confirm before turning it off'),
    steps: [
      label('홈에서 ‘종료’를 누르면 기기를 끌지 한 번 더 물어봐요.', 'Choose Shut down on the home screen to open the confirmation.'),
      label('계속 쓰려면 ‘취소’를 눌러 홈으로 돌아가세요.', 'Choose Cancel to return home and keep using the device.'),
      label('실제 기기에서 ‘전원 끄기’를 누르면 라즈베리파이만 꺼져요. 휴대폰은 그대로 켜져 있어요.', 'On the device, Power off shuts down the Raspberry Pi. Your phone stays on.')
    ],
    related: 'home', action: label('홈으로 돌아가기', 'Back to Home')
  },
  {
    id: 'helper', web: true, icon: 'desktop', name: label('웹 도우미', 'Web helper'),
    title: label('가족이 사진 앱을 짚어 주는 방법', 'Mark the Photos app for your family'),
    steps: [
      label('부모님이 공유에 동의하면 PC나 Mac에서 로그인하고 통화를 연결해요.', 'Once your family member agrees to share, sign in and connect from a PC or Mac.'),
      label('‘가리키기’로 한 곳을 짚거나 ‘칸 표시’로 사진 앱을 감싸요. 예시는 가로 4칸, 세로 7칸이에요.', 'Point to a spot or highlight Photos in a grid. This example uses four columns and seven rows.'),
      label('짧은 메모를 보내고 전달 표시를 확인해요. 안내가 끝나면 ‘연결 종료’를 눌러요.', 'Send a note and check its delivery status. End the connection when you’re done.')
    ],
    related: 'remote', action: label('부모님 쪽 화면 보기', 'See the parent’s view')
  },
  {
    id: 'ssh', web: true, icon: 'terminal', name: label('소유자용 SSH', 'Owner SSH'),
    title: label('통화 없이 기기 점검하기', 'Maintain the Pi outside a call'),
    steps: [
      label('소유자가 미리 등록한 PC나 Mac에서 SSH를 열어요. 통화와 휴대폰 화면 공유는 시작되지 않아요.', 'Open SSH on a paired owner PC or Mac. This starts neither a call nor phone sharing.'),
      label('직접 연결이나 TURN 중계를 골라요. 발급받은 일회용 비밀번호로 3분 안에 WebRTC 터널을 열어요.', 'Choose a direct connection or TURN relay. Use the one-time password within three minutes to open a WebRTC tunnel.'),
      label('기존 라즈베리파이 SSH 계정으로 다시 인증해야 관리 작업을 할 수 있어요.', 'Sign in separately with the Pi’s existing SSH credentials to start maintenance.')
    ],
    related: 'helper', action: label('웹 도우미로 돌아가기', 'Return to the web helper')
  }
];

const tour = document.querySelector('#tour-view');
const picker = document.querySelector('#tour-select');
const index = document.querySelector('#tour-index');
const picture = document.querySelector('#tour-image');
const tiles = document.querySelector('#tour-tiles');
const dialog = document.querySelector('#tour-dialog');
const related = document.querySelector('#tour-related');
const enlarge = document.querySelector('#tour-enlarge');
const examplePickers = document.querySelectorAll('.example-picker');
const assistCredit = document.querySelector('#assist-credit');
const svgNS = 'http://www.w3.org/2000/svg';
let current = 0;

for (const web of [false, true]) {
  const group = document.createElement('optgroup');
  group.label = web ? label('가족의 PC · Mac', 'PC or Mac') : label('부모님 앱', 'Parent app');
  picker.append(group);
  const heading = document.createElement('strong');
  heading.textContent = group.label;
  index.append(heading);
  for (const item of screens.filter(item => Boolean(item.web) === web)) {
    group.append(new Option(item.name, item.id));
    const entry = document.createElement('button');
    entry.type = 'button';
    entry.dataset.screen = item.id;
    const icon = document.createElementNS(svgNS, 'svg');
    const use = document.createElementNS(svgNS, 'use');
    use.setAttribute('href', '#' + item.icon);
    icon.setAttribute('aria-hidden', 'true');
    icon.append(use);
    entry.append(icon, item.name);
    index.append(entry);
    if (!web && item.id !== 'home' && item.id !== 'voice') {
      const tile = document.createElement('button');
      tile.type = 'button';
      tile.dataset.screen = item.id;
      tile.setAttribute('aria-label', item.name);
      tiles.append(tile);
    }
  }
}

function showScreen(id, initial = false) {
  current = Math.max(0, screens.findIndex(item => item.id === id || item.examples?.some(entry => entry.id === id)));
  const item = screens[current];
  const example = item.examples?.find(entry => entry.id === id);
  const view = example ? { ...item, ...example } : item;
  const caption = view.source ?? view.caption;
  picker.value = item.id;
  for (const entry of index.querySelectorAll('button')) {
    entry.setAttribute('aria-pressed', entry.dataset.screen === item.id);
  }
  tour.classList.toggle('wide', Boolean(item.web));
  tiles.hidden = item.id !== 'home';
  for (const group of examplePickers) {
    group.hidden = group.id !== item.id + '-picker';
    if (group.hidden) continue;
    for (const button of group.querySelectorAll('button')) {
      button.setAttribute('aria-pressed', button.dataset.screen === view.id);
    }
  }
  assistCredit.hidden = !view.source;
  if (view.source) {
    const original = document.querySelector('#assist-original');
    original.href = view.url;
    original.textContent = label('입력 화면 출처 · ', 'Source of test image · ') + view.source;
    document.querySelector('#assist-owner').textContent = label(
      '원본 화면의 권리는 ' + view.owner + ' 및 각 권리자에게 있습니다.',
      'Rights to the original screen belong to ' + view.owner + ' and the respective rights holders.'
    );
  }
  document.querySelector('#tour-count').textContent = String(current + 1).padStart(2, '0') + ' / ' + screens.length;
  document.querySelector('#tour-name').textContent = caption ? item.name + ' · ' + caption : item.name;
  document.querySelector('#tour-heading').textContent = view.title;
  document.querySelector('#tour-steps').replaceChildren(...view.steps.map(step => {
    const li = document.createElement('li');
    li.textContent = step;
    return li;
  }));
  related.firstElementChild.textContent = view.action;
  related.dataset.next = view.related;
  picture.alt = view.source
    ? view.source + label(' 화면에서 누를 곳과 실제 AI 답변을 보여 주는 Qt 앱 캡처', ' screen in the Korean Qt app with a tap target and an actual AI reply')
    : view.alt ?? item.name + label(' 예시 화면', ' sample screen in Korean');
  picture.width = item.web ? (item.id === 'ssh' ? 1350 : 1340) : 720;
  picture.height = item.web ? (item.id === 'ssh' ? 890 : 850) : 1280;
  picture.src = './assets/tour/' + view.id + '.png?v=1.1.0&rev=4';
  if (!initial) {
    const link = new URL(location);
    link.searchParams.set('screen', view.id);
    link.hash = 'tour';
    history.replaceState(null, '', link);
    const anchor = picker.offsetWidth ? tour : document.querySelector('#tour');
    if (!document.activeElement?.closest('.example-picker') && anchor.getBoundingClientRect().top < 0) {
      anchor.scrollIntoView({block: 'start'});
    }
  }
}

function move(direction) {
  showScreen(screens[(current + direction + screens.length) % screens.length].id);
}
for (const button of document.querySelectorAll('button[data-preview]')) {
  button.addEventListener('click', () => {
    showScreen(button.dataset.preview);
    tour.querySelector('.example-picker:not([hidden]) [aria-pressed="true"]').focus();
  });
  button.hidden = false;
}
tour.addEventListener('click', event => {
  const entry = event.target.closest('button[data-screen]');
  if (!entry) return;
  showScreen(entry.dataset.screen);
  if (tiles.contains(entry)) {
    const active = index.querySelector('[aria-pressed="true"]');
    (active.offsetWidth ? active : picker).focus({preventScroll: true});
  }
});
tour.addEventListener('keydown', event => {
  if (event.target === picker || event.altKey || event.metaKey || event.ctrlKey) return;
  const group = event.target.closest('.example-picker');
  if (group) {
    const buttons = Array.from(group.querySelectorAll('button'));
    const step = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -2, ArrowDown: 2}[event.key];
    if (!step || Math.abs(step) >= buttons.length) return;
    event.preventDefault();
    const selected = buttons[(buttons.indexOf(event.target) + step + buttons.length) % buttons.length];
    selected.focus({preventScroll: true});
    showScreen(selected.dataset.screen);
    return;
  }
  if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
  event.preventDefault();
  move(event.key === 'ArrowRight' ? 1 : -1);
  if (index.contains(event.target) || tiles.contains(event.target)) {
    index.querySelector('[aria-pressed="true"]').focus({preventScroll: true});
  }
});
picker.addEventListener('change', () => showScreen(picker.value));
document.querySelector('#previous').addEventListener('click', () => move(-1));
document.querySelector('#next').addEventListener('click', () => move(1));
related.addEventListener('click', () => showScreen(related.dataset.next));
for (const type of ['load', 'error']) {
  picture.addEventListener(type, () => {
    const failed = type === 'error';
    picture.parentElement.hidden = failed;
    enlarge.hidden = failed;
    document.querySelector('#tour-error').hidden = !failed;
  });
}
enlarge.addEventListener('click', () => {
  const image = dialog.querySelector('img');
  image.src = picture.src;
  image.alt = picture.alt;
  document.querySelector('#tour-caption').textContent = document.querySelector('#tour-name').textContent;
  document.querySelector('#tour-full').href = picture.src;
  dialog.showModal();
});
dialog.addEventListener('click', event => {
  if (event.target === dialog || event.target.closest('button')) dialog.close();
});
showScreen(url.searchParams.get('screen'), true);
tour.hidden = false;
