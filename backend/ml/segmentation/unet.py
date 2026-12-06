"""Arquitectura U-Net (encoder -> bottleneck -> decoder con skip connections) en Keras."""


def construir_unet(size: int = 256, filtros_base: int = 16, profundidad: int = 4):
    """
    Entrada: (size, size, 3) RGB en [0, 255] (se reescala dentro del modelo, igual que los clasificadores).
    Salida: (size, size, 3) con probabilidades de fondo, tejido sin lesión y lesión.
    """
    import tensorflow as tf

    L = tf.keras.layers

    def bloque(x, filtros):
        for _ in range(2):
            x = L.Conv2D(filtros, 3, padding="same", use_bias=False)(x)
            x = L.BatchNormalization()(x)
            x = L.Activation("relu")(x)
        return x

    entrada = tf.keras.Input((size, size, 3))
    x = L.Rescaling(1 / 255.0)(entrada)

    saltos = []
    for nivel in range(profundidad):  # encoder
        x = bloque(x, filtros_base * 2 ** nivel)
        saltos.append(x)
        x = L.MaxPooling2D()(x)

    x = bloque(x, filtros_base * 2 ** profundidad)  # bottleneck
    x = L.Dropout(0.2)(x)

    for nivel in reversed(range(profundidad)):  # decoder
        x = L.Conv2DTranspose(filtros_base * 2 ** nivel, 2, strides=2, padding="same")(x)
        x = L.Concatenate()([x, saltos[nivel]])
        x = bloque(x, filtros_base * 2 ** nivel)

    salida = L.Conv2D(3, 1, activation="softmax")(x)
    return tf.keras.Model(entrada, salida, name="unet_lesion")


def dice_loss(y_true, y_pred, suavizado: float = 1.0):
    import tensorflow as tf

    y_true = tf.reshape(tf.cast(y_true, tf.float32), (tf.shape(y_true)[0], -1))
    y_pred = tf.reshape(y_pred, (tf.shape(y_pred)[0], -1))
    inter = tf.reduce_sum(y_true * y_pred, axis=1)
    total = tf.reduce_sum(y_true, axis=1) + tf.reduce_sum(y_pred, axis=1)
    return 1.0 - tf.reduce_mean((2.0 * inter + suavizado) / (total + suavizado))


def perdida_bce_dice(y_true, y_pred):
    import tensorflow as tf

    bce = tf.reduce_mean(tf.keras.losses.binary_crossentropy(y_true, y_pred))
    return bce + dice_loss(y_true, y_pred)
