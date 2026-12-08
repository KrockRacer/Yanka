# Локальная тренировка LoRA и QLoRA

Скрипт [train_yanka_adapter.py](../scripts/train_yanka_adapter.py) загружает оригинальные BF16 Safetensors из локальной папки. Для текстового эксперимента используется `Qwen3_5ForCausalLM` и явное сопоставление имён весов исходной мультимодальной модели. Пилот проверяет количество токенов, EOS, роли, маркеры thinking, матрицу эмбеддингов 32768 × 2560 и связывание её с `lm_head`. GGUF Q4_K_M служит для инференса. Модель и адаптер сохраняются раздельно.

В отдельном Python 3.12 venv устанавливаются официальные CUDA-колёса и библиотеки. Колесо PyTorch 2.11.0+cu128 для Windows занимает около 2,75 ГБ при скачивании. Перед установкой проверяются свободное место и согласование объёма. Изолированное окружение хранится вне отслеживаемых файлов. [PyTorch](https://pytorch.org/get-started/previous-versions/) · [bitsandbytes на Windows](https://huggingface.co/docs/bitsandbytes/installation) · [PEFT QLoRA](https://huggingface.co/docs/peft/developer_guides/quantization)

```powershell
py -3.12 -m venv backups/yanka-adaptation/venv
$python = 'backups/yanka-adaptation/venv/Scripts/python.exe'
& $python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cu128 torch==2.11.0
& $python -m pip install --no-cache-dir transformers==5.26.0 peft==0.22.0 accelerate==1.16.0 bitsandbytes==0.50.2 psutil==7.2.2
$env:PYTHONPATH = 'backend'
$lab = 'C:/Users/danwild/AppData/Local/Temp/yanka-llm-1'
& $python -m scripts.yanka_dataset --weights "$lab/bel"
& $python -m scripts.train_yanka_adapter --weights "$lab/bel" --output backups/yanka-adaptation/smoke-r4 --length 256 --rank 4 --steps 1
```

Перед запуском освободить VRAM от локального сервера генерации, сверив процессы. Скрипт проверяет доступность минимум 3000 МиБ GPU и 9 ГиБ системной RAM на старте и ограничивает резерв CUDA. Начальный профиль использует NF4 с двойным квантованием, BF16 для вычислений, microbatch 1, gradient checkpointing, LoRA rank 4, обучаемые `q_proj`, `v_proj` и `in_proj_qkv`. Лог содержит loss, норму градиентов, время, RAM, VRAM и время CPU. На успехе проверяется чтение адаптера и совпадение логитов после восстановления.

Тренировочный цикл реализован на PyTorch и PEFT. Для цели одного контролируемого шага TRL и Unsloth не требуются. Совместимость с модифицированным словарём для этих двух альтернативных стеков отдельно не подтверждена.

## Измеренный пробный шаг

На RTX 3050 Ti с драйвером 621.47 отработали PyTorch 2.11.0+cu128, CUDA 12.8, Transformers 5.26.0, PEFT 0.22.0, Accelerate 1.16.0 и bitsandbytes 0.50.2. Загрузка текстового чекпойнта заняла 10,61 с. Шаг с NF4, rank 4 и лимитом 256 токенов занял 1,95 с. Training loss — 2,0392, норма градиента до ограничения — 3,3740. На одном валидационном примере loss изменился с 0,5774 до 0,5723.

В конце шага RAM процесса составила 1782 МиБ. Пиковое выделение PyTorch на GPU — 2242 МиБ, резерв — 2372 МиБ. После повторной загрузки адаптера логиты контрольного входа совпали. Замер относится к коротким примерам пилотного корпуса, фактический максимум у них — 91 токен. Он не подтверждает такой же расход VRAM на заполненном контексте 256 или 512.

Файл отдельного адаптера на одном шаге занял около 5,97 МБ в Safetensors и 2,99 МБ после конвертации в F16 GGUF. Для развёртывания применялся LoRA GGUF поверх исходного Q4_K_M. Этот путь сохраняет исходный токенизатор и требует меньше диска, чем полный объединённый чекпойнт BF16.

## Пилот на 100 примерах

После пробного шага выполнен один проход по 100 разным тренировочным примерам из доступных 108. Параметры — NF4, двойная квантизация, BF16 для вычислений, rank 4, alpha 8, microbatch 1, AdamW с 0,0001, clipping 1, gradient checkpointing и seed 47. Сумма времени шагов — 226,44 с, медиана — 2,11 с. Средний training loss — 1,213, средние по первым и последним десяти шагам — 1,655 и 0,493. На восьми отложенных диалогах validation loss снизился с 2,4119 до 1,1496. Сравнение логитов контрольного входа после записи и загрузки адаптера дало максимальное расхождение 0,0.

Наблюдавшийся пик RAM процесса — 1797 МиБ, пик выделений PyTorch — 2246 МиБ VRAM и резерв — 2394 МиБ. Минимальный остаток видимой процессу VRAM — 864 МиБ, включая влияние драйвера и контекста CUDA. Время CPU процесса при завершении проверки — около 176 с. На диске D: перед опытом было 15,15 ГиБ, после установки окружения и сохранения проверенного CUDA-wheel — около 7,6 ГиБ. Длительного теста на заполненном контексте и многократных эпохах пока нет.

Обычный конвертер экспортировал отдельный `attn_qkv.weight` для GDN, а действующий Q4_K_M хранит объединённый `attn_qkv_gate.weight`. Начальная загрузка LoRA из-за этого не прошла. Скрипт выравнивания проверяет размеры базы и добавляет нулевые строки только для части gate, оставляя исходные веса и данные LoRA для QKV сохранёнными.

```powershell
& $python -m scripts.train_yanka_adapter --weights "$lab/bel" --output backups/yanka-adaptation/pilot-r4-100 --length 256 --rank 4 --steps 100
# Используется проверенный конвертер llama.cpp из этапа 1.0.
& "$lab/.venv/Scripts/python.exe" "$lab/converter/convert_lora_to_gguf.py" --base "$lab/bel" --outtype f16 --outfile backups/yanka-adaptation/pilot-r4-100.gguf backups/yanka-adaptation/pilot-r4-100
$env:PYTHONPATH = "$lab/converter/gguf-py"
& "$lab/.venv/Scripts/python.exe" -m scripts.align_qwen_lora_gguf --base "$lab/bel-Q4_K_M.gguf" --adapter backups/yanka-adaptation/pilot-r4-100.gguf --output backups/yanka-adaptation/pilot-r4-100-fused.gguf
```

Для полного слияния в BF16 понадобятся исходные веса, рабочая память и отдельный выходной файл порядка 7,3 ГБ с запасом. Такой объединённый файл в этом эксперименте не создавался. Применение отдельного GGUF проверяется на исходном Q4_K_M. Возможное влияние разницы между NF4 обучения и Q4_K_M инференса учитывается при интерпретации бенчмарка.
