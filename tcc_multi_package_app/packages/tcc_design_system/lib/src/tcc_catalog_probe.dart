import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

/// Observa o frame da própria Image.network e a interseção com o viewport.
/// Não carrega imagens, não altera o cache e não substitui o estado do Cubit.
class TccCatalogProbe extends StatefulWidget {
  const TccCatalogProbe({
    required this.thumbnails,
    required this.onEvent,
    required this.builder,
    super.key,
  });
  final Map<int, String> thumbnails;
  final void Function(String event, Map<String, Object?> fields) onEvent;
  final Widget Function(BuildContext context, TccCatalogProbeState probe)
  builder;
  @override
  State<TccCatalogProbe> createState() => TccCatalogProbeState();
}

class TccCatalogProbeState extends State<TccCatalogProbe>
    with WidgetsBindingObserver {
  static int _nextGeneration = 0;
  final _viewportKey = GlobalKey();
  final Map<int, GlobalKey> _imageKeys = {};
  final Set<int> _decoded = {};
  final Set<int> _failed = {};
  late int _generation;
  bool _scheduled = false;
  String? _candidate;
  String? _ready;
  String? _error;
  int _frameChecks = 0;
  double _scrollOffset = 0;

  @override
  void initState() {
    super.initState();
    _generation = ++_nextGeneration;
    WidgetsBinding.instance.addObserver(this);
  }

  GlobalKey imageKey(int id) => _imageKeys.putIfAbsent(id, GlobalKey.new);
  ImageFrameBuilder imageFrame(int id) => (context, child, frame, synchronous) {
    if ((frame != null || synchronous) && _decoded.add(id)) _schedule();
    return child;
  };
  void imageError(int id) {
    if (_failed.add(id)) _schedule();
  }

  void _invalidate(String reason) {
    if (_ready != null) {
      widget.onEvent('catalog_invalidated', {
        'generation': _generation,
        'reason': reason,
      });
    }
    _candidate = null;
    _ready = null;
  }

  @override
  void didUpdateWidget(TccCatalogProbe oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!mapEquals(widget.thumbnails, oldWidget.thumbnails)) {
      _invalidate('catalog_changed');
      _generation = ++_nextGeneration;
      _decoded.clear();
      _failed.clear();
      _imageKeys.clear();
    }
  }

  @override
  void didChangeMetrics() {
    _invalidate('viewport_changed');
    _generation = ++_nextGeneration;
    _schedule();
  }

  void _schedule() {
    if (_scheduled || !mounted) return;
    _scheduled = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _scheduled = false;
      if (mounted) _check();
    });
    // Callback não agenda frame sozinho; também cobre imagem síncrona em cache.
    WidgetsBinding.instance.ensureVisualUpdate();
  }

  void _check() {
    _frameChecks++;
    final box = _viewportKey.currentContext?.findRenderObject();
    if (box is! RenderBox || !box.hasSize) return;
    if (ModalRoute.of(context)?.isCurrent == false) {
      _invalidate('route_not_current');
      return;
    }
    final media = MediaQuery.of(context);
    final viewport = (box.localToGlobal(Offset.zero) & box.size).intersect(
      Offset.zero & media.size,
    );
    if (viewport.isEmpty || _scrollOffset != 0) {
      _invalidate('catalog_not_at_top');
      return;
    }
    final visible = <int>[];
    final visibleRects = <List<double>>[];
    for (final id in widget.thumbnails.keys) {
      final imageBox = _imageKeys[id]?.currentContext?.findRenderObject();
      if (imageBox is RenderBox &&
          imageBox.hasSize &&
          (imageBox.localToGlobal(Offset.zero) & imageBox.size).overlaps(
            viewport,
          )) {
        visible.add(id);
        final rect = (imageBox.localToGlobal(Offset.zero) & imageBox.size)
            .intersect(viewport);
        visibleRects.add([rect.left, rect.top, rect.width, rect.height]);
      }
    }
    if (visible.isEmpty) return;
    if (visible.any(_failed.contains)) {
      _invalidate('visible_image_error');
      if (_error != 'visible_image_error') {
        _error = 'visible_image_error';
        widget.onEvent('catalog_invalid', {
          'generation': _generation,
          'reason': _error,
        });
      }
      return;
    }
    if (!visible.every(_decoded.contains)) return;
    final fields = <String, Object?>{
      'contract': 'catalog-ready-v1',
      'generation': _generation,
      'status': 'success',
      'catalog_ids': widget.thumbnails.keys.toList(),
      'visible_ids': visible,
      'visible_urls': [for (final id in visible) widget.thumbnails[id]],
      'visible_image_rects': visibleRects,
      'viewport': [
        viewport.left,
        viewport.top,
        viewport.width,
        viewport.height,
      ],
      'screen': [media.size.width, media.size.height],
      'device_pixel_ratio': media.devicePixelRatio,
      'text_scale_at_14': media.textScaler.scale(14) / 14,
      'scroll_offset': _scrollOffset,
      'images_decoded': true,
    };
    final signature = jsonEncode(fields);
    if (_ready == signature) return;
    if (_ready != null) _invalidate('visible_set_changed');
    if (_candidate != signature) {
      _candidate = signature;
      // Confere novamente no frame seguinte: o frame com a imagem já terminou.
      WidgetsBinding.instance.scheduleFrame();
      _schedule();
      return;
    }
    _ready = signature;
    widget.onEvent('catalog_ready', {
      ...fields,
      'post_frame_check': _frameChecks,
    });
  }

  @override
  Widget build(BuildContext context) {
    _schedule();
    return SizedBox.expand(
      key: _viewportKey,
      child: NotificationListener<ScrollNotification>(
        onNotification: (notification) {
          if (notification.depth == 0 &&
              _scrollOffset != notification.metrics.pixels) {
            _scrollOffset = notification.metrics.pixels;
            _invalidate('scroll_changed');
            _schedule();
          }
          return false;
        },
        child: widget.builder(context, this),
      ),
    );
  }

  @override
  void dispose() {
    _invalidate('catalog_disposed');
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }
}
