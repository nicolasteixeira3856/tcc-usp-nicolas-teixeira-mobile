import 'package:equatable/equatable.dart';

sealed class TccFailure extends Equatable implements Exception {
  const TccFailure(this.message);

  final String message;

  @override
  List<Object?> get props => [message];
}

class TccNetworkFailure extends TccFailure {
  const TccNetworkFailure(super.message);
}

class TccParsingFailure extends TccFailure {
  const TccParsingFailure(super.message);
}

class TccUnexpectedFailure extends TccFailure {
  const TccUnexpectedFailure(super.message);
}
