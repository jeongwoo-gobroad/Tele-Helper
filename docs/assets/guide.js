const language = document.querySelector('#language');
const url = new URL(location);
const english = url.searchParams.get('lang') === 'en';
if (english) {
  document.documentElement.lang = 'en';
  document.title = 'Tele-Helper 1.3.1 · Remote phone support for families';
  document.querySelector('meta[name="description"]').content =
    'Get phone help from family or AI. Explore automatic camera framing, call audio controls and local weather searches in Tele-Helper 1.3.1.';
  document.querySelector('meta[property="og:title"]').content = document.title;
  document.querySelector('meta[property="og:description"]').content = document.querySelector('meta[name="description"]').content;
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
    id: 'remote', icon: 'headset', name: label('가족한테 지원받기', 'Family support'),
    title: label('“사진은 어디에서 봐?”', '“Where are my photos?”'),
    steps: [
      label('휴대폰을 찾지 못하면 카메라 전체 화면을 공유해요. 휴대폰과 주변의 개인 정보를 가린 뒤 ‘동의하고 연결하기’를 누르세요.', 'If the phone is not detected, the call shares the full camera view. Cover private details on and around the phone before tapping ‘동의하고 연결하기’ to share.'),
      label('가족이 사진 앱에 빨간 테두리를 쳤어요. 아래 메모를 읽고 휴대폰에서 분홍색 사진 그림을 눌러요.', 'Your helper marks Photos in red. Read the note, then tap the pink icon on your phone.'),
      label('‘공유 끝내기’나 홈을 누르면 공유가 끝나요. 통화 요약은 지원 이력에서 다시 볼 수 있어요.', 'End sharing or tap Home to stop. Revisit the call summary in History.')
    ],
    related: 'helper', action: label('가족 쪽 화면 보기', 'See the helper’s view')
  },
  {
    id: 'reserve', icon: 'calendar', name: label('가족한테 지원예약', 'Request a call'),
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
      label('휴대폰을 찾지 못하면 주변도 사진에 담겨요. 화면을 확인한 뒤 하고 싶은 일을 말하세요. AI가 먼저 웹 검색 없이 원본과 격자 사진을 살펴봐요.', 'If the phone is not detected, the picture includes its surroundings. Check the view, then say what you want to do. AI first examines the original and grid images without a web search.'),
      label('확신도가 기준보다 낮을 때만 웹에서 답을 다시 확인해요. 자료가 나오면 ‘QR코드 표시하기’를 누르고 휴대폰으로 코드를 비춰 보세요.', 'AI checks the answer online only if confidence is below the cutoff. If sources are available, tap ‘QR코드 표시하기’ and scan the code to read one.'),
      label('표시와 안내가 같은 곳을 가리키는지 확인하고 휴대폰에서 눌러요. 다르면 누르지 말고 ‘잘 안돼요’를 골라요.', 'Check that the mark and the instructions agree before tapping your phone. If they differ, choose “잘 안돼요” (It didn’t work).')
    ],
    related: 'history', action: label('저장한 해결 방법 보기', 'Review the saved steps')
  },
  {
    id: 'chat', icon: 'speech', name: label('AI와 대화하기', 'AI chat'),
    title: label('숫자를 비교하고 출처 확인하기', 'Compare numbers and check sources'),
    steps: [
      label('오늘 날씨는 ‘웹 참고’를 꺼 둬도 자동으로 검색해요. 지명을 말하지 않으면 기기에 설정한 지역을 써요. 다른 질문도 꼭 검색하려면 ‘웹 참고’를 켜세요.', 'The app searches for today’s weather even when ‘웹 참고’ is off. If you leave out the place, it uses the device’s default area. Check ‘웹 참고’ to require a search for other questions.'),
      label('“쿠팡은 얼마예요?”라고 물어보세요. 공개 상품 페이지의 가격을 확인할 수 있는지 알려 줘요. 숫자는 막대그래프로 비교할 수 있어요. 배송비와 할인 조건도 살펴보세요.', 'Ask for a price on Coupang. AI tells you if it can verify a price on a public product page. A bar chart can help compare numbers. Check shipping and discount terms too.'),
      label('답변은 제목과 목록으로 읽기 쉽게 보여요. 길면 오른쪽 막대를 길게 눌러 굵게 만든 뒤 위아래로 끌어 보세요. 아래 ‘QR코드 표시하기’를 누르면 휴대폰으로 출처를 확인할 수 있어요.', 'Replies can include headings and lists. Hold the scroll bar on the right to widen it, then drag through the answer. Choose ‘QR코드 표시하기’ to scan the source with your phone.')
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
          label('학습은 난이도와 상황을 고르면 시작해요. 실제 회화는 난이도만 고르면 바로 대화할 수 있어요.', 'In Study, choose a level and a situation. In Conversation, pick a level and start talking.'),
          label('두 방식 모두 ‘웹 참고’를 직접 켰을 때만 검색해요. 연습을 시작할 때나 대화 중에 바꿀 수 있어요.', 'Both modes use search only when you turn on Use the web. You can change it before or during practice.')
        ],
        related: 'learn-study', action: label('일본어로 길 묻기', 'Ask for directions in Japanese')
      },
      {
        id: 'learn-study', caption: label('학습', 'Study'),
        title: label('“역은 어디예요?”', '“Where is the station?”'),
        alt: label('일본어 초급 학습에서 길을 묻고 한국어 뜻을 확인하는 예시', 'A beginner Japanese lesson with directions and Korean explanations'),
        steps: [
          label('‘학습’에서 일본어, 초급, 길 묻기를 고른 예시예요. 국기와 언어 이름을 확인하세요.', 'This example uses beginner Japanese and the directions scenario in Study. Check the flag and language name.'),
          label('“駅はどこですか。”라고 물으면 “駅はあちらです。”라고 답해요. 역이 저쪽에 있다는 뜻이에요.', 'Ask “駅はどこですか。” The reply “駅はあちらです。” means the station is over there.'),
          label('한자 駅 위에 적힌 えき가 읽는 법이에요. 한국어 뜻을 확인하고 소리 내어 따라 해 보세요.', 'The small えき above 駅 shows how to read it. Check the Korean meaning and try saying the phrase aloud.')
        ],
        related: 'learn-conversation', action: label('일본어 프리토킹 보기', 'See free conversation in Japanese')
      },
      {
        id: 'learn-conversation', caption: label('실제 회화', 'Conversation'),
        title: label('어제 산책한 이야기를 꺼내요', 'Talk about a walk in the park'),
        alt: label('일본어 프리토킹에서 공원 이야기를 나누는 화면. 한자 위에는 읽는 법이 보입니다.', 'A free conversation about a park in Japanese with furigana above kanji'),
        steps: [
          label('영어 또는 일본어와 난이도를 고르세요. AI가 어떤 이야기를 하고 싶은지 물어요.', 'Choose English or Japanese and a level. AI asks what you would like to talk about.'),
          label('어제 공원에 다녀왔다고 말하니 공원에 무엇이 있었는지 물어봐요. 다른 이야기로 넘어가도 돼요.', 'Here the learner mentions a walk. AI asks what was in the park. You can change the subject at any time.'),
          label('한 번 이상 말을 주고받은 뒤 ‘회화 끝내고 한국어 리뷰 보기’를 눌러요.', 'After at least one exchange, tap ‘회화 끝내고 한국어 리뷰 보기’ to finish and get feedback in Korean.')
        ],
        related: 'learn-review', action: label('한국어 리뷰 읽기', 'Read the review in Korean')
      },
      {
        id: 'learn-review', caption: label('한국어 리뷰', 'Review in Korean'),
        title: label('공원에서 무엇을 봤나요?', 'What did you see in the park?'),
        alt: label('한국어 리뷰에 공원의 꽃과 나무를 소개하는 일본어 예문과 뜻을 함께 보여 주는 화면', 'Feedback in Korean and a Japanese example about flowers and trees with its translation'),
        steps: [
          label('어제 공원을 산책했다는 말이 자연스러웠다고 알려 줘요.', 'The review says the learner described yesterday’s walk naturally.'),
          label('다음에는 공원에 꽃과 나무가 많았다고 덧붙여 보세요. 예문 아래에 한국어 뜻이 나와요.', 'Try adding that the park had lots of flowers and trees. The example includes a Korean translation.'),
          label('‘난이도 다시 고르기’를 누르면 같은 언어로 새 대화를 시작할 수 있어요.', 'Tap ‘난이도 다시 고르기’ to choose a level for a new conversation in the same language.')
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
    title: label('장치와 화면 설정 바꾸기', 'Adjust devices and display settings'),
    steps: [
      label('‘디버깅’을 끄고 와이파이 옆 헤드셋을 누르면 소리를 조절할 수 있어요. 녹색이면 이어폰과 마이크가 모두 연결됐어요. 빨간 사선이 보이면 설정에서 어느 쪽이 빠졌는지 확인하세요.', 'Turn off Debugging and tap the headset beside Wi-Fi to adjust volume. Green means both the earpiece and microphone are connected. If you see a red slash, check which one is missing in Settings.'),
      label('화면 모드와 글자 크기, 소리와 마이크 증폭을 바꿔요. 자동 모드는 대구의 일출과 일몰을 따라요. 기본 5분 뒤 어두워진 화면은 처음 누르면 밝아져요. 0분을 고르면 계속 밝게 유지돼요.', 'Set the theme, text size, volume and microphone gain. Auto follows sunrise and sunset in Daegu. By default, the screen dims after five idle minutes. Tap once to wake it or choose 0 to disable dimming.'),
      label('AI 지원에서 ‘잘 안돼요’로 몇 번 연속 답하면 ‘깊은 사고’를 제안할지 정해요. 기본은 2회예요. 1~10회로 바꾸거나 0회로 제안만 끌 수 있어요.', 'Choose how many times in a row you answer “It didn’t work” before phone help offers Deep thinking. Choose 1–10 replies (default 2), or 0 to turn off suggestions.')
    ],
    related: 'voice', action: label('AI 목소리 설정 열기', 'Explore voice settings'),
    examples: [
      { id: 'settings', caption: label('기본 설정', 'General') },
      {
        id: 'wifi', caption: label('와이파이', 'Wi-Fi'),
        title: label('우리 집 와이파이 찾기', 'Find your home Wi-Fi'),
        alt: label('연결된 와이파이와 앱 시작 시 연결할 곳, 주변 와이파이의 신호 세기를 보여 주는 예시', 'Sample current and preferred Wi-Fi networks and nearby signal strengths in the Korean app'),
        steps: [
          label('화면 위쪽 그림으로 와이파이 신호를 확인해요. ‘약함’이면 공유기 가까이로 옮겨 보세요.', 'The icon at the top shows the Wi-Fi signal. If it says ‘약함’ (weak), move closer to the router.'),
          label('설정에서 ‘와이파이’를 열고 공유기에 적힌 이름을 골라요. 목록에 없으면 ‘다시 찾기’를 눌러요.', 'Open Wi-Fi in Settings and choose the name on your router. Tap ‘다시 찾기’ to scan again.'),
          label('앱은 마지막에 연결한 비밀번호 있는 와이파이 한 곳을 기억해요. ‘자동 연결 해제’를 누르면 앱에 저장한 정보만 지워져요.', 'The app remembers the last password-protected network you joined. Tap ‘자동 연결 해제’ to remove the app’s saved details. The system can still remember the network.')
        ],
        related: 'wifi-keyboard', action: label('비밀번호 자판 보기', 'See the password keyboard')
      },
      {
        id: 'wifi-keyboard', caption: label('비밀번호', 'Password'),
        title: label('화면 자판으로 입력하기', 'Type on the touch screen'),
        alt: label('와이파이 비밀번호 여덟 글자를 점으로 가린 화면 자판 예시', 'On-screen Wi-Fi keyboard with eight sample characters hidden behind dots'),
        steps: [
          label('공유기에 적힌 비밀번호를 입력해요. 큰 영어 글자는 ‘대문자’, 특수문자는 ‘기호’를 눌러 찾아요.', 'Enter the password on the router label. Tap ‘대문자’ for capital letters or ‘기호’ for symbols.'),
          label('주변에 보는 사람이 없을 때 ‘보기’를 누르면 입력한 글자가 잠시 보여요. 틀린 글자는 ‘한 자 지우기’로 지워요.', 'When you have privacy, tap ‘보기’ to check the letters briefly. Tap ‘한 자 지우기’ to delete the last character.'),
          label('이름을 확인하고 ‘연결하기’를 눌러요. 다음에 앱을 열 때 기억한 와이파이가 보이면 자동으로 연결을 시도해요.', 'Check the name and tap ‘연결하기’ to join. Next time you open the app, it tries to join the remembered network if it is nearby.')
        ],
        related: 'settings', action: label('설정으로 돌아가기', 'Return to Settings')
      }
    ]
  },
  {
    id: 'voice', icon: 'sound', name: label('AI 목소리 설정', 'AI voice'),
    title: label('천천히, 듣기 좋은 크기로', 'Listen at your own pace'),
    steps: [
      label('처음에는 기기에서 읽어 줘요. 한 줄을 고른 뒤 한국어, 일본어, 영어 듣기를 눌러 보세요.', 'On-device speech is the default. Select a row and preview Korean, Japanese or US English.'),
      label('OpenAI로 읽기를 고르면 읽을 글을 전송하고 요금이 들 수 있어요. 두 방식에서 고른 목소리는 따로 기억해요.', 'OpenAI speech sends the text to OpenAI and may incur charges. Each option remembers its own voice.'),
      label('말하는 속도는 70~130%, 목소리 크기는 0~100%로 조절해요. 예시에서는 속도 90%, 크기 80%예요. 가족과 통화하는 소리는 그대로예요.', 'Adjust the reading speed from 70 to 130% and the AI volume from 0 to 100%. This example uses 90% speed and 80% volume. Call volume stays the same.')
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
      label('부모님이 공유에 동의하면 PC나 Mac에서 로그인하고 연결해요. 마이크와 스피커를 고르세요. 말을 주고받을 때 송신과 수신 표시가 바뀌는지 확인해요. 끊기면 ‘소리 다시 연결’을 누르세요.', 'When your family member agrees to share, sign in on a PC or Mac and connect. Choose your microphone and speaker. Check the outgoing and incoming indicators as you take turns talking. Use ‘소리 다시 연결’ to reconnect audio.'),
      label('‘가리키기’로 한 곳을 짚거나 ‘칸 표시’로 사진 앱을 감싸요. 예시는 가로 4칸, 세로 8칸이에요.', 'Point to a spot or highlight Photos in a grid. This example uses four columns and eight rows.'),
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
  picture.src = './assets/tour/' + view.id + '.png?v=1.3.1';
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
    const example = tour.querySelector('.example-picker:not([hidden]) [aria-pressed="true"]');
    const selection = picker.offsetWidth ? picker : index.querySelector('[aria-pressed="true"]');
    (example ?? selection).focus();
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
    const columns = group.id === 'settings-picker' ? 3 : 2;
    const step = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -columns, ArrowDown: columns}[event.key];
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
