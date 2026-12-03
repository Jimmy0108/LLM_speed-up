"""Export Breeze ASR 25 with INT8 weights and BF16 source loading."""
import argparse
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default='MediaTek-Research/Breeze-ASR-25',
                        help='Hugging Face model ID or downloaded Transformers directory')
    parser.add_argument('--output', type=Path, default=Path('models/breeze-asr-25-int8'))
    args = parser.parse_args()
    os.environ.setdefault('OMP_NUM_THREADS', '2')
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
    from optimum.exporters.openvino import main_export
    from optimum.intel import OVConfig, OVWeightQuantizationConfig
    from openvino import save_model
    from openvino_tokenizers import convert_tokenizer
    from transformers import WhisperTokenizerFast

    main_export(
        args.model, output=args.output, task='automatic-speech-recognition-with-past',
        model_loading_kwargs={'torch_dtype': 'bfloat16', 'low_cpu_mem_usage': True},
        ov_config=OVConfig(quantization_config=OVWeightQuantizationConfig(bits=8, group_size=-1)),
    )
    tokenizer = WhisperTokenizerFast.from_pretrained(args.output, local_files_only=True)
    encoder, decoder = convert_tokenizer(tokenizer, with_detokenizer=True)
    save_model(encoder, args.output / 'openvino_tokenizer.xml')
    save_model(decoder, args.output / 'openvino_detokenizer.xml')


if __name__ == '__main__':
    main()
