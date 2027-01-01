import React, { Component } from 'react';
import ReactCSSTransitionGroup from 'react-addons-css-transition-group';
import Modal from './Modal';

export default class App extends Component {
  constructor() {
    super();
    this.state = {
      mounted: false
    };
    this.handleSubmit = this.handleSubmit.bind(this);
  }

  componentDidMount() {
    this.setState({
      mounted: true
    })
  }

  handleSubmit(e) {
    e.preventDefault();
    this.setState({
      mounted: false
    });
  }

  render() {
    var child;

    if (this.state.mounted) {
      child = (<Modal onSubmit={this.handleSubmit} />);
    }

    return (
      <div className='App'>
        <ReactCSSTransitionGroup
          transitionName='example'
          transitionEnterTimeout={500}
          transitionLeaveTimeout={300}
          >
          {child}
        </ReactCSSTransitionGroup>
      </div>
    );
  }
}
