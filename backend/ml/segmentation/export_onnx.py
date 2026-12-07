"""Exporta los pesos del piloto para inferencia ONNX en CPU."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keras", type=Path)
    parser.add_argument("onnx", type=Path)
    args = parser.parse_args()

    import tensorflow as tf
    import tf2onnx

    model = tf.keras.models.load_model(args.keras, compile=False)
    signature = (tf.TensorSpec((1, *model.input_shape[1:]), tf.float32, name="rgb"),)

    @tf.function(input_signature=signature)
    def infer(rgb):
        return model(rgb, training=False)

    tf2onnx.convert.from_function(infer, input_signature=signature, opset=17, output_path=str(args.onnx))


if __name__ == "__main__":
    main()
